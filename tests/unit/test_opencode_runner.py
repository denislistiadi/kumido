"""Tests for OpenCodeCliRunner using python-based mock CLI commands."""

import asyncio
import json
import sys
import time
from contextlib import suppress
from pathlib import Path

import psutil
import pytest

from src.domain.errors import RunnerCancelledError, RunnerTimeoutError
from src.domain.handoff import Verdict
from src.domain.ports.runner import AgentRunRequest
from src.infrastructure.runners.opencode import OpenCodeCliRunner

VALID_HANDOFF_SCRIPT = """
import json, pathlib, sys
print("stdout line", flush=True)
print("stderr line", file=sys.stderr, flush=True)
pathlib.Path(".kumido").mkdir(exist_ok=True)
payload = {
    "role": "coder",
    "verdict": "PASS",
    "summary": "Implemented the card.",
    "changed_files": ["src/app.py"],
    "commands_run": ["pytest"],
    "findings": [],
    "artifacts": [],
}
pathlib.Path(".kumido/handoff.json").write_text(
    json.dumps(payload),
    encoding="utf-8",
)
"""


def _runner_for(script: str) -> OpenCodeCliRunner:
    return OpenCodeCliRunner(command=(sys.executable, "-c", script))


def _request(
    worktree: Path,
    *,
    timeout_seconds: float = 10.0,
    require_handoff: bool = True,
    opencode_agent: str | None = None,
) -> AgentRunRequest:
    worktree.mkdir(parents=True, exist_ok=True)
    return AgentRunRequest(
        role_id="coder",
        model="opencode/test-model",
        prompt="implement the card",
        worktree_path=worktree,
        timeout_seconds=timeout_seconds,
        require_handoff=require_handoff,
        opencode_agent=opencode_agent,
    )


def _is_alive(pid: int) -> bool:
    try:
        process = psutil.Process(pid)
        return process.is_running() and process.status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


async def _wait_for_death(pid: int, max_wait_seconds: float = 5.0) -> bool:
    deadline = time.monotonic() + max_wait_seconds
    while time.monotonic() < deadline:
        if not _is_alive(pid):
            return True
        await asyncio.sleep(0.05)
    return not _is_alive(pid)


async def test_streams_stdout_and_stderr_and_validates_handoff(
    tmp_path: Path,
) -> None:
    logs: list[str] = []

    async def on_log(line: str) -> None:
        logs.append(line)

    result = await _runner_for(VALID_HANDOFF_SCRIPT).run(
        _request(tmp_path / "wt"),
        on_log=on_log,
    )

    assert result.exit_code == 0
    assert result.verdict is Verdict.PASS
    assert result.handoff is not None
    assert result.handoff.role == "coder"
    assert result.handoff.summary == "Implemented the card."
    assert result.diagnostic is None
    assert "stdout line" in logs
    assert "stderr line" in logs
    assert result.duration_seconds >= 0


async def test_passes_opencode_api_key_to_subprocess(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENCODE_API_KEY", "zen-test-key")
    script = (
        "import os, pathlib\n"
        "pathlib.Path('env.txt').write_text(\n"
        "    os.environ.get('OPENCODE_API_KEY', 'missing'), encoding='utf-8'\n"
        ")\n"
    )
    worktree = tmp_path / "wt"

    result = await _runner_for(script).run(_request(worktree))

    assert result.exit_code == 0
    assert (worktree / "env.txt").read_text(encoding="utf-8") == "zen-test-key"


async def test_sets_no_color_in_subprocess_environment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("NO_COLOR", "0")
    script = (
        "import os, pathlib\n"
        "pathlib.Path('no-color.txt').write_text(\n"
        "    os.environ.get('NO_COLOR', 'missing'), encoding='utf-8'\n"
        ")\n"
    )
    worktree = tmp_path / "wt"

    result = await _runner_for(script).run(
        _request(worktree, require_handoff=False)
    )

    assert result.exit_code == 0
    assert (worktree / "no-color.txt").read_text(encoding="utf-8") == "1"


async def test_passes_configured_opencode_agent_to_cli(tmp_path: Path) -> None:
    script = (
        "import json, pathlib, sys\n"
        "pathlib.Path('argv.json').write_text(json.dumps(sys.argv), encoding='utf-8')\n"
    )
    worktree = tmp_path / "wt"

    result = await _runner_for(script).run(
        _request(worktree, require_handoff=False, opencode_agent="build")
    )

    assert result.exit_code == 0
    argv = json.loads((worktree / "argv.json").read_text(encoding="utf-8"))
    assert argv[1] == "run"
    assert argv[argv.index("--agent") + 1] == "build"
    assert argv[argv.index("--model") + 1] == "opencode/test-model"
    assert argv[-1] == "implement the card"


@pytest.mark.parametrize("opencode_agent", [None, "", "   "])
async def test_omits_agent_flag_when_opencode_agent_is_unset_or_blank(
    tmp_path: Path,
    opencode_agent: str | None,
) -> None:
    script = (
        "import json, pathlib, sys\n"
        "pathlib.Path('argv.json').write_text(json.dumps(sys.argv), encoding='utf-8')\n"
    )
    worktree = tmp_path / "wt"

    result = await _runner_for(script).run(
        _request(
            worktree,
            require_handoff=False,
            opencode_agent=opencode_agent,
        )
    )

    assert result.exit_code == 0
    argv = json.loads((worktree / "argv.json").read_text(encoding="utf-8"))
    assert "run" in argv
    assert "--agent" not in argv
    assert "--model" in argv


async def test_strips_ansi_escape_sequences_from_streamed_logs(
    tmp_path: Path,
) -> None:
    script = (
        "import sys\n"
        "print('\\x1b[32mgreen line\\x1b[0m', flush=True)\n"
        "print('\\x1b[2K\\x1b[31mred line\\x1b[0m', file=sys.stderr, flush=True)\n"
    )
    logs: list[str] = []

    async def on_log(line: str) -> None:
        logs.append(line)

    result = await _runner_for(script).run(
        _request(tmp_path / "wt", require_handoff=False),
        on_log=on_log,
    )

    assert result.exit_code == 0
    assert "green line" in logs
    assert "red line" in logs
    assert all("\x1b" not in line for line in logs)


@pytest.mark.parametrize(
    ("script", "expected_fragment"),
    [
        ("print('no handoff', flush=True)", "not found"),
        (
            "import pathlib\n"
            "pathlib.Path('.kumido').mkdir()\n"
            "pathlib.Path('.kumido/handoff.json').write_text('{broken', encoding='utf-8')\n",
            "Invalid handoff",
        ),
        (
            "import json, pathlib\n"
            "pathlib.Path('.kumido').mkdir()\n"
            "payload = {'role': 'coder', 'verdict': 'MAYBE', 'summary': 'x'}\n"
            "pathlib.Path('.kumido/handoff.json').write_text(\n"
            "    json.dumps(payload), encoding='utf-8'\n"
            ")\n",
            "Invalid handoff",
        ),
    ],
)
async def test_falls_back_to_needs_human_when_handoff_is_unusable(
    tmp_path: Path,
    script: str,
    expected_fragment: str,
) -> None:
    result = await _runner_for(script).run(_request(tmp_path / "wt"))

    assert result.exit_code == 0
    assert result.handoff is None
    assert result.verdict is Verdict.NEEDS_HUMAN
    assert result.diagnostic is not None
    assert expected_fragment in result.diagnostic


async def test_ignores_missing_or_invalid_handoff_when_not_required(
    tmp_path: Path,
) -> None:
    missing = await _runner_for("print('planner finished', flush=True)").run(
        _request(tmp_path / "missing", require_handoff=False)
    )
    assert missing.exit_code == 0
    assert missing.verdict is Verdict.PASS
    assert missing.handoff is None
    assert missing.diagnostic is None

    invalid_script = (
        "import pathlib\n"
        "pathlib.Path('.kumido').mkdir(exist_ok=True)\n"
        "pathlib.Path('.kumido/handoff.json').write_text('{broken', encoding='utf-8')\n"
    )
    invalid = await _runner_for(invalid_script).run(
        _request(tmp_path / "invalid", require_handoff=False)
    )
    assert invalid.exit_code == 0
    assert invalid.verdict is Verdict.PASS
    assert invalid.handoff is None
    assert invalid.diagnostic is None


async def test_returns_fail_verdict_when_handoff_not_required_and_exit_is_nonzero(
    tmp_path: Path,
) -> None:
    result = await _runner_for("import sys; sys.exit(3)").run(
        _request(tmp_path / "wt", require_handoff=False)
    )

    assert result.exit_code == 3
    assert result.verdict is Verdict.FAIL
    assert result.handoff is None
    assert result.diagnostic is None


async def test_timeout_raises_and_terminates_process(tmp_path: Path) -> None:
    script = "import time; print('started', flush=True); time.sleep(30)"
    started = time.monotonic()

    with pytest.raises(RunnerTimeoutError) as exc_info:
        await _runner_for(script).run(
            _request(tmp_path / "wt", timeout_seconds=0.5)
        )

    assert time.monotonic() - started < 10
    assert exc_info.value.timeout_seconds == 0.5


async def test_cancel_kills_process_tree(tmp_path: Path) -> None:
    worktree = tmp_path / "wt"
    request = _request(worktree)
    script = (
        "import os, pathlib, subprocess, sys, time\n"
        "child = subprocess.Popen(\n"
        "    [sys.executable, '-c', 'import time; time.sleep(60)']\n"
        ")\n"
        "pathlib.Path('pids.txt').write_text(\n"
        "    f'{os.getpid()}\\n{child.pid}\\n', encoding='utf-8'\n"
        ")\n"
        "print('spawned', flush=True)\n"
        "time.sleep(60)\n"
    )
    logs: list[str] = []
    spawned = asyncio.Event()

    async def on_log(line: str) -> None:
        logs.append(line)
        if line == "spawned":
            spawned.set()

    cancel_event = asyncio.Event()
    run_task = asyncio.create_task(
        _runner_for(script).run(request, on_log=on_log, cancel_event=cancel_event)
    )
    pids_file = worktree / "pids.txt"
    child_pids: list[int] = []
    try:
        await asyncio.wait_for(spawned.wait(), timeout=10)
        assert pids_file.exists()
        child_pids = [
            int(line)
            for line in pids_file.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len(child_pids) == 2
        parent_pid, child_pid = child_pids
        assert _is_alive(child_pid)

        cancel_event.set()
        with pytest.raises(RunnerCancelledError):
            await run_task

        assert await _wait_for_death(parent_pid)
        assert await _wait_for_death(child_pid)
        assert "spawned" in logs
    finally:
        if not run_task.done():
            cancel_event.set()
            with suppress(Exception):
                await run_task
        for pid in child_pids:
            if _is_alive(pid):
                with suppress(psutil.NoSuchProcess, psutil.AccessDenied):
                    psutil.Process(pid).kill()
