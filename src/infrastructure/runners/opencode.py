"""Run OpenCode CLI agents with streaming logs and process tree control."""

import asyncio
import os
import time
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path

import psutil
from pydantic import ValidationError

from src.domain.errors import (
    RunnerCancelledError,
    RunnerError,
    RunnerTimeoutError,
)
from src.domain.handoff import HandoffPayload, Verdict
from src.domain.ports.runner import AgentRunRequest, AgentRunResult, LogCallback
from src.infrastructure.log_sanitize import strip_ansi


class OpenCodeCliRunner:
    """Execute an agent CLI command inside a card worktree."""

    def __init__(self, command: Sequence[str] | None = None) -> None:
        parts = tuple(command) if command is not None else ("opencode",)
        if not parts or not parts[0]:
            raise RunnerError("Runner command must not be empty")
        self._command = parts

    async def run(
        self,
        request: AgentRunRequest,
        *,
        on_log: LogCallback | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> AgentRunResult:
        """Run the CLI, stream logs, and validate the resulting handoff file."""
        self._validate_request(request)
        if cancel_event is not None and cancel_event.is_set():
            raise RunnerCancelledError("Agent run cancelled before start")

        command = self._build_command(request)
        started_at = time.monotonic()
        process = await self._spawn(command, request.worktree_path, self._build_env())
        assert process.stdout is not None
        assert process.stderr is not None

        stdout_task = asyncio.create_task(self._pump_lines(process.stdout, on_log))
        stderr_task = asyncio.create_task(self._pump_lines(process.stderr, on_log))
        wait_task = asyncio.create_task(process.wait())
        cancel_task = (
            asyncio.create_task(cancel_event.wait()) if cancel_event is not None else None
        )

        try:
            await self._wait_for_completion(
                wait_task,
                cancel_task,
                request.timeout_seconds,
            )
        except BaseException:
            await self._abort_process(
                process,
                wait_task,
                cancel_task,
                stdout_task,
                stderr_task,
            )
            raise

        exit_code = await wait_task
        if cancel_task is not None:
            cancel_task.cancel()
            with suppress(asyncio.CancelledError):
                await cancel_task
        await asyncio.gather(stdout_task, stderr_task)
        duration_seconds = time.monotonic() - started_at
        if request.require_handoff:
            handoff, verdict, diagnostic = self._read_handoff(request.worktree_path)
        else:
            handoff = None
            verdict = Verdict.PASS if exit_code == 0 else Verdict.FAIL
            diagnostic = None
        return AgentRunResult(
            exit_code=exit_code,
            verdict=verdict,
            handoff=handoff,
            diagnostic=diagnostic,
            duration_seconds=duration_seconds,
        )

    @staticmethod
    def _validate_request(request: AgentRunRequest) -> None:
        if not request.role_id.strip():
            raise RunnerError("Agent role id must not be blank")
        if not request.model.strip():
            raise RunnerError("Agent model must not be blank")
        if not request.prompt.strip():
            raise RunnerError("Agent prompt must not be blank")
        if request.timeout_seconds <= 0:
            raise RunnerError("Agent timeout_seconds must be positive")
        if not request.worktree_path.is_dir():
            raise RunnerError(f"Worktree directory not found: {request.worktree_path}")

    def _build_command(self, request: AgentRunRequest) -> tuple[str, ...]:
        agent = (request.opencode_agent or "").strip()
        agent_args: tuple[str, ...] = ("--agent", agent) if agent else ()
        return (
            *self._command,
            "run",
            *agent_args,
            "--model",
            request.model,
            request.prompt,
        )

    @staticmethod
    def _build_env() -> dict[str, str]:
        """Inherit the worker environment and disable colored CLI output."""
        env = dict(os.environ)
        env["NO_COLOR"] = "1"
        return env

    @staticmethod
    async def _spawn(
        command: tuple[str, ...],
        worktree_path: Path,
        env: dict[str, str],
    ) -> asyncio.subprocess.Process:
        try:
            return await asyncio.create_subprocess_exec(
                *command,
                cwd=str(worktree_path),
                env=env,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            raise RunnerError(f"Failed to start agent CLI: {exc}") from exc

    @staticmethod
    async def _wait_for_completion(
        wait_task: asyncio.Task[int],
        cancel_task: asyncio.Task[bool] | None,
        timeout_seconds: float,
    ) -> None:
        if cancel_task is None:
            done, _ = await asyncio.wait(
                {wait_task},
                timeout=timeout_seconds,
                return_when=asyncio.FIRST_COMPLETED,
            )
        else:
            done, _ = await asyncio.wait(
                {wait_task, cancel_task},
                timeout=timeout_seconds,
                return_when=asyncio.FIRST_COMPLETED,
            )
        if wait_task in done:
            return
        if cancel_task is not None and cancel_task in done:
            raise RunnerCancelledError("Agent run cancelled")
        raise RunnerTimeoutError(timeout_seconds)

    @staticmethod
    async def _pump_lines(
        stream: asyncio.StreamReader,
        on_log: LogCallback | None,
    ) -> None:
        buffer = ""
        while True:
            chunk = await stream.read(4096)
            if not chunk:
                break
            buffer += chunk.decode("utf-8", errors="replace")
            while "\n" in buffer:
                line, buffer = buffer.split("\n", 1)
                await _emit_line(on_log, line.rstrip("\r"))
        if buffer:
            await _emit_line(on_log, buffer.rstrip("\r"))

    @staticmethod
    async def _abort_process(
        process: asyncio.subprocess.Process,
        wait_task: asyncio.Task[int],
        cancel_task: asyncio.Task[bool] | None,
        stdout_task: asyncio.Task[None],
        stderr_task: asyncio.Task[None],
    ) -> None:
        if process.returncode is None:
            await _terminate_process_tree(process.pid)
        await asyncio.wait({wait_task}, timeout=5)
        if not wait_task.done():
            wait_task.cancel()
            with suppress(asyncio.CancelledError):
                await wait_task
        for task in (stdout_task, stderr_task):
            if not task.done():
                task.cancel()
        await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)
        if cancel_task is not None:
            if not cancel_task.done():
                cancel_task.cancel()
            with suppress(asyncio.CancelledError):
                await cancel_task

    @staticmethod
    def _read_handoff(
        worktree_path: Path,
    ) -> tuple[HandoffPayload | None, Verdict, str | None]:
        handoff_path = worktree_path / ".kumido" / "handoff.json"
        if not handoff_path.is_file():
            return None, Verdict.NEEDS_HUMAN, f"Handoff file not found: {handoff_path}"
        try:
            raw = handoff_path.read_text(encoding="utf-8")
        except OSError as exc:
            return (
                None,
                Verdict.NEEDS_HUMAN,
                f"Unable to read handoff file {handoff_path}: {exc}",
            )
        try:
            payload = HandoffPayload.model_validate_json(raw)
        except ValidationError as exc:
            return (
                None,
                Verdict.NEEDS_HUMAN,
                f"Invalid handoff payload in {handoff_path}: {exc}",
            )
        return payload, payload.verdict, None


async def _emit_line(on_log: LogCallback | None, line: str) -> None:
    if on_log is not None:
        await on_log(strip_ansi(line))


async def _terminate_process_tree(pid: int) -> None:
    await asyncio.to_thread(_terminate_process_tree_sync, pid)


def _terminate_process_tree_sync(pid: int) -> None:
    try:
        parent = psutil.Process(pid)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return
    try:
        children = parent.children(recursive=True)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        children = []

    processes = [*children, parent]
    for process in processes:
        with suppress(psutil.NoSuchProcess, psutil.AccessDenied):
            process.terminate()
    _, alive = psutil.wait_procs(processes, timeout=3)
    for process in alive:
        with suppress(psutil.NoSuchProcess, psutil.AccessDenied):
            process.kill()
    if alive:
        psutil.wait_procs(alive, timeout=2)
