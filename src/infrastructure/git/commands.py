"""Subprocess wrapper for Git commands with safe bind-mount defaults."""

import asyncio
import os
from dataclasses import dataclass
from pathlib import Path

from src.domain.errors import WorktreeError

_IDENTITY_ARGS = (
    "-c",
    "user.name=Kumido",
    "-c",
    "user.email=kumido@local",
    "-c",
    "commit.gpgsign=false",
)


@dataclass(frozen=True, slots=True)
class GitResult:
    """Captured output of one git invocation."""

    args: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    def failure_message(self) -> str:
        command = " ".join(("git", *self.args))
        detail = self.stderr.strip() or self.stdout.strip()
        return f"Command failed ({self.returncode}): {command}: {detail}"


def identity_args() -> tuple[str, ...]:
    """Return config overrides used for commits and merges inside local repos."""
    return _IDENTITY_ARGS


async def execute_git(cwd: Path | None, *args: str) -> GitResult:
    """Run git with safe.directory and core.fileMode overrides on every call."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    command = (
        "git",
        "-c",
        "safe.directory=*",
        "-c",
        "core.fileMode=false",
        *args,
    )
    try:
        process = await asyncio.create_subprocess_exec(
            *command,
            cwd=str(cwd) if cwd is not None else None,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
    except OSError as exc:
        raise WorktreeError(f"Unable to start git: {exc}") from exc

    stdout_bytes, stderr_bytes = await process.communicate()
    return GitResult(
        args=tuple(args),
        returncode=process.returncode if process.returncode is not None else -1,
        stdout=stdout_bytes.decode("utf-8", errors="replace"),
        stderr=stderr_bytes.decode("utf-8", errors="replace"),
    )
