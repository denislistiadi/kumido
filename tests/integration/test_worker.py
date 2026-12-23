"""Integration tests for the ARQ worker, Redis Pub/Sub, and orphan recovery."""

import asyncio
import subprocess
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID, uuid4

import pytest
import redis.asyncio as aioredis
from arq.connections import ArqRedis, create_pool
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.config import Settings, get_settings
from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.card import Card
from src.domain.entities.project import Project
from src.domain.errors import RunnerCancelledError
from src.domain.handoff import HandoffFinding, HandoffPayload, Verdict
from src.domain.ports.runner import AgentRunRequest, AgentRunResult, LogCallback
from src.infrastructure.db.repositories import (
    SqlAgentRunRepository,
    SqlAuditEventRepository,
    SqlCardRepository,
    SqlHandoffReportRepository,
    SqlProjectRepository,
)
from src.infrastructure.git.worktree_manager import GitWorktreeManager
from src.infrastructure.queue.arq_queue import (
    LOG_STREAM_EOF,
    ArqJobQueue,
    control_channel,
    log_channel,
    redis_settings_from_url,
)
from src.infrastructure.queue.worker import (
    WorkerDependencies,
    build_worker,
    build_worker_dependencies,
    cleanup_card_worktree,
    execute_agent_run,
    worker_startup,
)

ROOT = Path(__file__).resolve().parents[2]


def _redis_url_with_db(url: str, database: int) -> str:
    parts = urlsplit(url)
    host = "127.0.0.1" if parts.hostname in {"localhost", "::1"} else parts.hostname
    netloc = f"{host}:{parts.port}" if parts.port is not None else (host or "")
    return urlunsplit(parts._replace(netloc=netloc, path=f"/{database}"))


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout


def _commit_file(worktree: Path, relative_path: str, content: str, message: str) -> None:
    target = worktree / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    _git(worktree, "add", relative_path)
    _git(
        worktree,
        "-c",
        "user.name=Kumido Test",
        "-c",
        "user.email=test@kumido.local",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-m",
        message,
    )


def _create_source_repo(root: Path) -> Path:
    repo = root / "source-repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Kumido Test")
    _git(repo, "config", "user.email", "test@kumido.local")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "README.md").write_text("base line\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "initial commit")
    return repo


def _worker_settings(
    tmp_path: Path,
    test_database_url: str,
    test_redis_url: str,
    *,
    max_concurrency: int = 2,
) -> Settings:
    return get_settings().model_copy(
        update={
            "database_url": test_database_url,
            "redis_url": test_redis_url,
            "workspaces_root": tmp_path / "workspaces",
            "projects_root": tmp_path,
            "configs_dir": ROOT / "configs",
            "max_concurrency": max_concurrency,
        }
    )


async def _seed_card(
    session_factory: async_sessionmaker[AsyncSession],
    repo_path: Path,
    *,
    column_id: str = "coding",
    retry_count: int = 0,
    code: str = "KMD-1",
) -> tuple[Project, Card]:
    async with session_factory() as session:
        project = await SqlProjectRepository(session).save(
            Project(
                id=uuid4(),
                name="Demo",
                slug="demo",
                repo_url=str(repo_path),
            )
        )
        card = await SqlCardRepository(session).save(
            Card(
                id=uuid4(),
                project_id=project.id,
                code=code,
                title="Export report",
                brief="Add CSV export to the reporting endpoint.",
                acceptance_criteria=["Endpoint returns 200"],
                column_id=column_id,
                retry_count=retry_count,
            )
        )
        await session.commit()
    return project, card


async def _wait_until[T](
    probe: Callable[[], Awaitable[T | None]],
    *,
    max_wait_seconds: float = 10.0,
    interval: float = 0.05,
) -> T:
    deadline = time.monotonic() + max_wait_seconds
    while time.monotonic() < deadline:
        value = await probe()
        if value is not None:
            return value
        await asyncio.sleep(interval)
    raise AssertionError(f"Condition not met within {max_wait_seconds} seconds")


async def _read_card(
    session_factory: async_sessionmaker[AsyncSession],
    card_id: UUID,
) -> Card | None:
    async with session_factory() as session:
        return await SqlCardRepository(session).get_by_id(card_id)


async def _read_runs(
    session_factory: async_sessionmaker[AsyncSession],
    card_id: UUID,
) -> list[AgentRun]:
    async with session_factory() as session:
        return await SqlAgentRunRepository(session).list_by_card(card_id)


@pytest.fixture
async def test_redis_url() -> AsyncIterator[str]:
    url = _redis_url_with_db(get_settings().redis_url, 15)
    client: Redis = aioredis.from_url(url)
    await client.flushdb()
    try:
        yield url
    finally:
        await client.flushdb()
        await client.aclose()


class _BlockingCoderRunner:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.requests: list[AgentRunRequest] = []

    async def run(
        self,
        request: AgentRunRequest,
        *,
        on_log: LogCallback | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> AgentRunResult:
        self.requests.append(request)
        handoff_path = request.worktree_path / ".kumido" / "handoff.json"
        assert not handoff_path.exists(), "stale handoff file must be deleted before running"
        assert on_log is not None
        await on_log("boot line")
        self.started.set()
        await asyncio.wait_for(self.release.wait(), timeout=10)
        _commit_file(
            request.worktree_path,
            "export.py",
            "def export():\n    return []\n",
            "add export",
        )
        await on_log("finished line")
        payload = HandoffPayload(
            role="coder",
            verdict=Verdict.PASS,
            summary="Implemented export endpoint.",
            changed_files=["export.py"],
            commands_run=["pytest"],
        )
        metadata_dir = request.worktree_path / ".kumido"
        metadata_dir.mkdir(exist_ok=True)
        handoff_path.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
        return AgentRunResult(
            exit_code=0,
            verdict=Verdict.PASS,
            handoff=payload,
            diagnostic=None,
            duration_seconds=0.05,
        )


async def test_worker_streams_logs_flushes_periodically_and_persists_diff(
    tmp_path: Path,
    test_database_url: str,
    test_redis_url: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    source_repo = _create_source_repo(tmp_path)
    project, card = await _seed_card(session_factory, source_repo)
    settings = _worker_settings(tmp_path, test_database_url, test_redis_url)
    pre_manager = GitWorktreeManager(settings.workspaces_root, settings.projects_root)
    await pre_manager.ensure_repo(project.slug, project.repo_url, default_branch="main")
    worktree = await pre_manager.create_worktree(project.slug, card.code, base_branch="main")
    stale_dir = worktree.worktree_path / ".kumido"
    stale_dir.mkdir(exist_ok=True)
    (stale_dir / "handoff.json").write_text('{"stale": true}', encoding="utf-8")

    runner = _BlockingCoderRunner()
    deps = build_worker_dependencies(
        settings,
        runner=runner,
        log_flush_interval_seconds=0.05,
    )
    redis_pool: ArqRedis = await create_pool(redis_settings_from_url(test_redis_url))
    ctx = {"deps": deps, "redis": redis_pool}

    subscriber = aioredis.from_url(test_redis_url, decode_responses=True)
    pubsub = subscriber.pubsub()
    await pubsub.psubscribe("kumido:logs:*")
    confirmation = await pubsub.get_message(ignore_subscribe_messages=False, timeout=2)
    assert confirmation is not None
    logged_messages: list[tuple[str, str]] = []

    async def collect_logs() -> None:
        async for message in pubsub.listen():
            if message and message.get("type") == "pmessage":
                logged_messages.append((str(message["channel"]), str(message["data"])))

    collector = asyncio.create_task(collect_logs())
    execute_task = asyncio.create_task(execute_agent_run(ctx, str(card.id), "coder"))
    try:
        await asyncio.wait_for(runner.started.wait(), timeout=5)
        running_run = await _wait_until(
            lambda: _first_run_with_log(session_factory, card.id, "boot line")
        )
        assert running_run.status is AgentRunStatus.RUNNING
        assert running_run.log_text == "boot line\n"
        runner.release.set()
        await asyncio.wait_for(execute_task, timeout=10)
        await _wait_until(
            lambda: _eof_published(logged_messages),
            max_wait_seconds=2.0,
        )
    finally:
        runner.release.set()
        if not execute_task.done():
            execute_task.cancel()
            with suppress(asyncio.CancelledError):
                await execute_task
        collector.cancel()
        with suppress(asyncio.CancelledError):
            await collector
        await pubsub.aclose()
        await subscriber.aclose()
        await redis_pool.aclose()
        await deps.engine.dispose()

    assert len(runner.requests) == 1
    assert runner.requests[0].worktree_path == worktree.worktree_path

    runs = await _read_runs(session_factory, card.id)
    assert len(runs) == 1
    run = runs[0]
    assert run.status is AgentRunStatus.COMPLETED
    assert run.exit_code == 0
    assert run.started_at is not None
    assert run.finished_at is not None
    assert run.commit_sha == _git(worktree.worktree_path, "rev-parse", "HEAD").strip()
    assert run.diff_text is not None
    assert "+def export():" in run.diff_text
    assert "boot line" in run.log_text
    assert "finished line" in run.log_text

    assert logged_messages
    channels = {channel for channel, _ in logged_messages}
    assert channels == {log_channel(run.id)}
    payloads = [payload for _, payload in logged_messages]
    assert "boot line" in payloads
    assert "finished line" in payloads
    assert payloads[-1] == LOG_STREAM_EOF

    async with session_factory() as session:
        reports = await SqlHandoffReportRepository(session).list_by_card(card.id)
        audits = await SqlAuditEventRepository(session).list_by_card(card.id)
    assert len(reports) == 1
    assert reports[0].verdict is Verdict.PASS
    assert reports[0].payload.summary == "Implemented export endpoint."
    assert any(
        event.event_type == "card.moved"
        and event.actor == "agent:coder"
        and event.metadata["to"] == "qa_review"
        and event.metadata["run_id"] == str(run.id)
        for event in audits
    )

    saved_card = await _read_card(session_factory, card.id)
    assert saved_card is not None
    assert saved_card.column_id == "qa_review"
    assert saved_card.worktree_path == str(worktree.worktree_path)
    assert saved_card.branch_name == "kumido/kmd-1"

    queued = await redis_pool.queued_jobs()
    assert any(
        job.function == "execute_agent_run" and tuple(job.args) == (str(card.id), "qa")
        for job in queued
    )


async def _eof_published(messages: list[tuple[str, str]]) -> bool | None:
    if messages and messages[-1][1] == LOG_STREAM_EOF:
        return True
    return None


async def _first_run_with_log(
    session_factory: async_sessionmaker[AsyncSession],
    card_id: UUID,
    fragment: str,
) -> AgentRun | None:
    for run in await _read_runs(session_factory, card_id):
        if fragment in run.log_text:
            return run
    return None


class _CancelWaitingRunner:
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.requests: list[AgentRunRequest] = []

    async def run(
        self,
        request: AgentRunRequest,
        *,
        on_log: LogCallback | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> AgentRunResult:
        self.requests.append(request)
        assert on_log is not None
        assert cancel_event is not None
        await on_log("started")
        self.started.set()
        await cancel_event.wait()
        raise RunnerCancelledError("cancelled by control signal")


async def test_worker_cancellation_via_redis_control_channel(
    tmp_path: Path,
    test_database_url: str,
    test_redis_url: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    source_repo = _create_source_repo(tmp_path)
    _, card = await _seed_card(session_factory, source_repo)
    settings = _worker_settings(tmp_path, test_database_url, test_redis_url)
    runner = _CancelWaitingRunner()
    deps = build_worker_dependencies(
        settings,
        runner=runner,
        log_flush_interval_seconds=0.05,
    )
    redis_pool: ArqRedis = await create_pool(redis_settings_from_url(test_redis_url))
    ctx = {"deps": deps, "redis": redis_pool}
    execute_task = asyncio.create_task(execute_agent_run(ctx, str(card.id), "coder"))
    try:
        await asyncio.wait_for(runner.started.wait(), timeout=5)
        run = await _wait_until(lambda: _running_run(session_factory, card.id))
        await _wait_until(lambda: _has_control_subscriber(redis_pool, run.id))
        await ArqJobQueue(redis_pool).request_cancel(run.id)
        await asyncio.wait_for(execute_task, timeout=5)
    finally:
        if not execute_task.done():
            execute_task.cancel()
            with suppress(asyncio.CancelledError):
                await execute_task
        await redis_pool.aclose()
        await deps.engine.dispose()

    runs = await _read_runs(session_factory, card.id)
    assert len(runs) == 1
    cancelled = runs[0]
    assert cancelled.status is AgentRunStatus.CANCELLED
    assert cancelled.finished_at is not None
    assert "started" in cancelled.log_text
    assert "[cancelled]" in cancelled.log_text

    saved_card = await _read_card(session_factory, card.id)
    assert saved_card is not None
    assert saved_card.column_id == "coding"
    assert saved_card.is_blocked is False

    async with session_factory() as session:
        reports = await SqlHandoffReportRepository(session).list_by_card(card.id)
        audits = await SqlAuditEventRepository(session).list_by_card(card.id)
    assert reports == []
    assert any(
        event.event_type == "run.cancelled"
        and event.actor == "system"
        and event.metadata["run_id"] == str(cancelled.id)
        for event in audits
    )


async def _running_run(
    session_factory: async_sessionmaker[AsyncSession],
    card_id: UUID,
) -> AgentRun | None:
    for run in await _read_runs(session_factory, card_id):
        if run.status is AgentRunStatus.RUNNING:
            return run
    return None


async def _has_control_subscriber(redis_pool: ArqRedis, run_id: UUID) -> bool | None:
    result = await redis_pool.pubsub_numsub(control_channel(run_id))
    return True if result and result[0][1] > 0 else None


class _QaFailCoderPassRunner:
    def __init__(self) -> None:
        self.requests: list[AgentRunRequest] = []
        self.qa_runs = 0
        self.coder_runs = 0

    async def run(
        self,
        request: AgentRunRequest,
        *,
        on_log: LogCallback | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> AgentRunResult:
        handoff_path = request.worktree_path / ".kumido" / "handoff.json"
        assert not handoff_path.exists(), "stale handoff file must be deleted before running"
        self.requests.append(request)
        if request.role_id == "qa":
            self.qa_runs += 1
            payload = HandoffPayload(
                role="qa",
                verdict=Verdict.FAIL,
                summary=f"QA round {self.qa_runs} failed.",
                findings=[
                    HandoffFinding(
                        file="export.py",
                        line=1,
                        severity="high",
                        message=f"QA finding round {self.qa_runs}: handle empty dataset",
                    )
                ],
            )
            verdict = Verdict.FAIL
        else:
            assert request.role_id == "coder"
            self.coder_runs += 1
            payload = HandoffPayload(
                role="coder",
                verdict=Verdict.PASS,
                summary=f"Coder round {self.coder_runs} passed.",
                changed_files=["export.py"],
            )
            verdict = Verdict.PASS
        metadata_dir = request.worktree_path / ".kumido"
        metadata_dir.mkdir(exist_ok=True)
        handoff_path.write_text(payload.model_dump_json(), encoding="utf-8")
        if on_log is not None:
            await on_log(f"{request.role_id} finished")
        return AgentRunResult(
            exit_code=0,
            verdict=verdict,
            handoff=payload,
            diagnostic=None,
            duration_seconds=0.01,
        )


async def test_worker_auto_handoff_qa_fail_to_coder_until_blocked(
    tmp_path: Path,
    test_database_url: str,
    test_redis_url: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    source_repo = _create_source_repo(tmp_path)
    _, card = await _seed_card(
        session_factory,
        source_repo,
        column_id="qa_review",
        retry_count=0,
    )
    settings = _worker_settings(
        tmp_path,
        test_database_url,
        test_redis_url,
        max_concurrency=1,
    )
    runner = _QaFailCoderPassRunner()
    deps = build_worker_dependencies(
        settings,
        runner=runner,
        log_flush_interval_seconds=0.02,
    )
    worker = build_worker(deps, poll_delay=0.05)
    enqueue_redis: ArqRedis = await create_pool(redis_settings_from_url(test_redis_url))
    worker_task = asyncio.create_task(worker.async_run())
    try:
        await ArqJobQueue(enqueue_redis).enqueue_agent_run(card.id, "qa")
        await _wait_until(
            lambda: _card_is_blocked(session_factory, card.id),
            max_wait_seconds=15,
        )
    finally:
        if worker.main_task is not None:
            worker.main_task.cancel()
        with suppress(asyncio.CancelledError):
            await worker_task
        await worker.close()
        await enqueue_redis.aclose()

    saved_card = await _read_card(session_factory, card.id)
    assert saved_card is not None
    assert saved_card.column_id == "blocked"
    assert saved_card.is_blocked is True
    assert saved_card.retry_count == 2

    runs = await _read_runs(session_factory, card.id)
    assert len(runs) == 5
    assert sum(run.role_id == "qa" for run in runs) == 3
    assert sum(run.role_id == "coder" for run in runs) == 2
    assert all(run.status is AgentRunStatus.COMPLETED for run in runs)
    coder_prompts = [run.prompt_snapshot for run in runs if run.role_id == "coder"]
    assert len(coder_prompts) == 2
    assert any("QA finding round 1" in prompt for prompt in coder_prompts)
    assert any("QA finding round 2" in prompt for prompt in coder_prompts)
    assert runner.qa_runs == 3
    assert runner.coder_runs == 2
    assert len({request.worktree_path for request in runner.requests}) == 1
    assert all(request.worktree_path.is_dir() for request in runner.requests)

    async with session_factory() as session:
        reports = await SqlHandoffReportRepository(session).list_by_card(card.id)
        audits = await SqlAuditEventRepository(session).list_by_card(card.id)
    assert len(reports) == 5
    assert sum(report.verdict is Verdict.FAIL for report in reports) == 3
    assert sum(report.verdict is Verdict.PASS for report in reports) == 2
    assert sum(event.event_type == "card.moved" for event in audits) == 5
    blocked_events = [event for event in audits if event.event_type == "card.blocked"]
    assert len(blocked_events) == 1
    assert blocked_events[0].actor == "system"
    assert blocked_events[0].metadata["reason"] == "max_retries_exhausted"
    assert blocked_events[0].metadata["retry_count"] == 2


async def _card_is_blocked(
    session_factory: async_sessionmaker[AsyncSession],
    card_id: UUID,
) -> Card | None:
    card = await _read_card(session_factory, card_id)
    if card is not None and card.column_id == "blocked" and card.is_blocked:
        return card
    return None


async def test_worker_startup_recovers_orphaned_running_runs(
    tmp_path: Path,
    test_database_url: str,
    test_redis_url: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    source_repo = _create_source_repo(tmp_path)
    _, card = await _seed_card(session_factory, source_repo)
    now = datetime.now(UTC)
    async with session_factory() as session:
        runs = SqlAgentRunRepository(session)
        running = await runs.save(
            AgentRun(
                id=uuid4(),
                card_id=card.id,
                role_id="coder",
                model_used="opencode/test",
                prompt_snapshot="prompt",
                status=AgentRunStatus.RUNNING,
                started_at=now,
            )
        )
        pending = await runs.save(
            AgentRun(
                id=uuid4(),
                card_id=card.id,
                role_id="qa",
                model_used="opencode/test",
                prompt_snapshot="prompt",
            )
        )
        completed = await runs.save(
            AgentRun(
                id=uuid4(),
                card_id=card.id,
                role_id="qa",
                model_used="opencode/test",
                prompt_snapshot="prompt",
                status=AgentRunStatus.COMPLETED,
                exit_code=0,
            )
        )
        await session.commit()

    settings = _worker_settings(tmp_path, test_database_url, test_redis_url)
    deps = build_worker_dependencies(settings)
    try:
        await worker_startup({"deps": deps})
    finally:
        await deps.engine.dispose()

    stored = await _read_runs(session_factory, card.id)
    by_id = {run.id: run for run in stored}
    assert by_id[running.id].status is AgentRunStatus.FAILED
    assert by_id[running.id].finished_at is not None
    assert by_id[pending.id].status is AgentRunStatus.PENDING
    assert by_id[completed.id].status is AgentRunStatus.COMPLETED

    async with session_factory() as session:
        audits = await SqlAuditEventRepository(session).list_by_card(card.id)
    assert len(audits) == 1
    event = audits[0]
    assert event.actor == "system"
    assert event.event_type == "run.failed"
    assert event.metadata["reason"] == "worker_restarted"
    assert event.metadata["run_id"] == str(running.id)


class _NoopRunner:
    async def run(
        self,
        request: AgentRunRequest,
        *,
        on_log: LogCallback | None = None,
        cancel_event: asyncio.Event | None = None,
    ) -> AgentRunResult:
        raise AssertionError("runner should not be invoked")


async def test_cleanup_worktree_job_removes_card_worktree(
    tmp_path: Path,
    test_database_url: str,
    test_redis_url: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    source_repo = _create_source_repo(tmp_path)
    project, card = await _seed_card(session_factory, source_repo)
    settings = _worker_settings(tmp_path, test_database_url, test_redis_url)
    manager = GitWorktreeManager(settings.workspaces_root, settings.projects_root)
    await manager.ensure_repo(project.slug, project.repo_url, default_branch="main")
    info = await manager.create_worktree(project.slug, card.code, base_branch="main")
    assert info.worktree_path.is_dir()

    deps: WorkerDependencies = build_worker_dependencies(settings, runner=_NoopRunner())
    try:
        await cleanup_card_worktree({"deps": deps}, card.id)
    finally:
        await deps.engine.dispose()
    assert not info.worktree_path.exists()
    assert _git(source_repo, "branch", "--list", "kumido/kmd-1").strip() == ""


async def test_cleanup_worktree_job_keeps_branch_when_requested(
    tmp_path: Path,
    test_database_url: str,
    test_redis_url: str,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    source_repo = _create_source_repo(tmp_path)
    project, card = await _seed_card(session_factory, source_repo)
    settings = _worker_settings(tmp_path, test_database_url, test_redis_url)
    manager = GitWorktreeManager(settings.workspaces_root, settings.projects_root)
    await manager.ensure_repo(project.slug, project.repo_url, default_branch="main")
    info = await manager.create_worktree(project.slug, card.code, base_branch="main")
    assert info.worktree_path.is_dir()

    deps: WorkerDependencies = build_worker_dependencies(settings, runner=_NoopRunner())
    try:
        await cleanup_card_worktree({"deps": deps}, card.id, True)
    finally:
        await deps.engine.dispose()
    assert not info.worktree_path.exists()
    assert _git(source_repo, "branch", "--list", "kumido/kmd-1").strip() != ""
