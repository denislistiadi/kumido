"""ARQ worker jobs, live log/cancel handling, and orphan recovery."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import structlog
from arq.connections import ArqRedis
from arq.worker import Worker
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.config import Settings
from src.domain.agents import AgentRegistry, AgentRoleDefinition
from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.entities.handoff_report import HandoffReport
from src.domain.entities.project import Project
from src.domain.errors import (
    CardBlockedError,
    CardNotFoundError,
    ConfigError,
    InvalidTransitionError,
    ProjectNotFoundError,
    RunnerCancelledError,
    RunnerError,
    RunnerTimeoutError,
    WorktreeError,
)
from src.domain.handoff import Verdict
from src.domain.ports.runner import AgentRunner, AgentRunRequest, AgentRunResult
from src.domain.ports.worktree import WorktreeInfo, WorktreeManager
from src.domain.state_machine import AgentOutcome, WorkflowStateMachine
from src.infrastructure.config_loader import YAMLConfigLoader
from src.infrastructure.db.repositories import (
    SqlAgentRunRepository,
    SqlAuditEventRepository,
    SqlCardRepository,
    SqlHandoffReportRepository,
    SqlProjectRepository,
)
from src.infrastructure.db.session import build_engine, build_session_factory
from src.infrastructure.git.worktree_manager import GitWorktreeManager
from src.infrastructure.log_sanitize import append_log_line, strip_ansi
from src.infrastructure.queue.arq_queue import (
    LOG_STREAM_EOF,
    ArqJobQueue,
    control_channel,
    log_channel,
    redis_settings_from_url,
)
from src.infrastructure.queue.planner_worker import (
    execute_planner_job,
    recover_orphaned_plans,
)
from src.infrastructure.queue.prompt_builder import AgentPromptBuilder
from src.infrastructure.runners.opencode import OpenCodeCliRunner

_VERDICT_OUTCOMES: dict[Verdict, AgentOutcome] = {
    Verdict.PASS: AgentOutcome.PASS,
    Verdict.FAIL: AgentOutcome.FAIL,
    Verdict.NEEDS_HUMAN: AgentOutcome.NEEDS_HUMAN,
}


@dataclass(slots=True)
class WorkerDependencies:
    """Process-wide resources shared by every ARQ job in a worker."""

    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    registry: AgentRegistry
    workflow_loader: YAMLConfigLoader
    worktree_manager: WorktreeManager
    runner: AgentRunner
    prompt_builder: AgentPromptBuilder
    semaphore: asyncio.Semaphore
    log_flush_interval_seconds: float = 2.0
    _state_machines: dict[str, WorkflowStateMachine] = field(
        default_factory=dict, init=False, repr=False
    )

    def state_machine_for(self, workflow_name: str) -> WorkflowStateMachine:
        """Load and cache the state machine for a project workflow name."""
        machine = self._state_machines.get(workflow_name)
        if machine is None:
            workflow = self.workflow_loader.load_workflow(
                workflow_name,
                agents=self.registry,
            )
            machine = WorkflowStateMachine(workflow)
            self._state_machines[workflow_name] = machine
        return machine


@dataclass(slots=True)
class _PreparedRun:
    card: Card
    project: Project
    role: AgentRoleDefinition
    run: AgentRun


def build_worker_dependencies(
    settings: Settings,
    *,
    runner: AgentRunner | None = None,
    worktree_manager: WorktreeManager | None = None,
    prompt_builder: AgentPromptBuilder | None = None,
    log_flush_interval_seconds: float = 2.0,
) -> WorkerDependencies:
    """Create concrete worker dependencies from validated settings."""
    engine = build_engine(settings.database_url)
    loader = YAMLConfigLoader(settings.configs_dir)
    registry = loader.load_agent_registry()
    return WorkerDependencies(
        settings=settings,
        engine=engine,
        session_factory=build_session_factory(engine),
        registry=registry,
        workflow_loader=loader,
        worktree_manager=worktree_manager
        or GitWorktreeManager(
            settings.workspaces_root,
            settings.projects_root,
        ),
        runner=runner or OpenCodeCliRunner(),
        prompt_builder=prompt_builder or AgentPromptBuilder(),
        semaphore=asyncio.Semaphore(settings.max_concurrency),
        log_flush_interval_seconds=log_flush_interval_seconds,
    )


def build_worker(
    deps: WorkerDependencies,
    *,
    burst: bool = False,
    handle_signals: bool = True,
    poll_delay: float = 0.5,
) -> Worker:
    """Construct an ARQ worker wired to Kumido jobs and lifecycle hooks."""
    max_timeout = max(
        (role.timeout_seconds for role in deps.registry.roles.values()),
        default=300,
    )
    return Worker(
        functions=[execute_agent_run, run_planner, cleanup_card_worktree],
        redis_settings=redis_settings_from_url(deps.settings.redis_url),
        on_startup=worker_startup,
        on_shutdown=worker_shutdown,
        ctx={"deps": deps},
        max_jobs=deps.settings.max_concurrency,
        job_timeout=max_timeout + 60,
        burst=burst,
        handle_signals=handle_signals,
        poll_delay=poll_delay,
        health_check_interval=10,
        health_check_key="kumido:worker:health",
    )


async def worker_startup(ctx: dict[str, Any]) -> None:
    """Recover orphaned RUNNING runs before the worker starts polling jobs."""
    deps = _get_deps(ctx)
    recovered = await recover_orphaned_runs(deps.session_factory)
    recovered_plans = await recover_orphaned_plans(deps.session_factory)
    structlog.get_logger("kumido.worker").info(
        "worker.started",
        app_env=deps.settings.app_env,
        max_concurrency=deps.settings.max_concurrency,
        recovered_runs=recovered,
        recovered_plans=recovered_plans,
    )


async def worker_shutdown(ctx: dict[str, Any]) -> None:
    """Dispose database resources when the worker stops."""
    deps = _get_deps(ctx)
    await deps.engine.dispose()
    structlog.get_logger("kumido.worker").info("worker.stopped")


async def recover_orphaned_runs(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Mark runs left in RUNNING by a previous worker process as FAILED."""
    now = datetime.now(UTC)
    async with session_factory() as session:
        runs = SqlAgentRunRepository(session)
        audits = SqlAuditEventRepository(session)
        orphaned = await runs.list_by_status(AgentRunStatus.RUNNING)
        for run in orphaned:
            run.status = AgentRunStatus.FAILED
            run.finished_at = now
            await runs.save(run)
            await audits.record(
                AuditEvent(
                    id=uuid4(),
                    card_id=run.card_id,
                    actor="system",
                    event_type="run.failed",
                    metadata={
                        "run_id": str(run.id),
                        "role_id": run.role_id,
                        "reason": "worker_restarted",
                        "status": AgentRunStatus.FAILED.value,
                    },
                )
            )
        await session.commit()
    if orphaned:
        structlog.get_logger("kumido.worker.recovery").warning(
            "worker.orphaned_runs_recovered",
            count=len(orphaned),
        )
    return len(orphaned)


async def execute_agent_run(
    ctx: dict[str, Any],
    card_id: str | UUID,
    role_id: str,
) -> None:
    """Execute one agent role for a card inside the worker concurrency limit."""
    deps = _get_deps(ctx)
    redis = _get_redis(ctx)
    resolved_card_id = card_id if isinstance(card_id, UUID) else UUID(str(card_id))
    async with deps.semaphore:
        await _execute_agent_run(deps, redis, resolved_card_id, role_id)


async def run_planner(
    ctx: dict[str, Any],
    plan_id: str | UUID,
) -> None:
    """Execute one AI planner job inside the worker concurrency limit."""
    deps = _get_deps(ctx)
    redis = _get_redis(ctx)
    resolved_plan_id = plan_id if isinstance(plan_id, UUID) else UUID(str(plan_id))
    async with deps.semaphore:
        await execute_planner_job(deps, redis, resolved_plan_id)


async def _execute_agent_run(
    deps: WorkerDependencies,
    redis: ArqRedis,
    card_id: UUID,
    role_id: str,
) -> None:
    logger = structlog.get_logger("kumido.worker.run")
    try:
        prepared = await _prepare_run(deps, card_id, role_id)
    except (CardNotFoundError, ProjectNotFoundError, ConfigError) as exc:
        logger.error(
            "worker.run_prepare_failed",
            card_id=str(card_id),
            role_id=role_id,
            error=str(exc),
        )
        return

    try:
        info = await _prepare_worktree(deps.worktree_manager, prepared.project, prepared.card)
    except WorktreeError as exc:
        logger.error(
            "worker.worktree_failed",
            run_id=str(prepared.run.id),
            card_id=str(card_id),
            error=str(exc),
        )
        await _finalize_error_run(
            deps,
            redis,
            prepared,
            [],
            reason=f"worktree setup failed: {exc}",
            exit_code=-1,
        )
        return

    prepared.card = await _attach_worktree(deps, prepared.card, info)
    log_lines: list[str] = []
    log_lock = asyncio.Lock()
    cancel_event = asyncio.Event()
    flusher_task = asyncio.create_task(
        _flush_logs_periodically(deps, prepared.run.id, log_lines, log_lock)
    )
    listener_task = asyncio.create_task(
        _listen_for_cancel(redis, prepared.run.id, cancel_event)
    )

    async def on_log(line: str) -> None:
        clean_line = append_log_line(log_lines, line)
        await redis.publish(log_channel(prepared.run.id), clean_line)

    request = AgentRunRequest(
        role_id=prepared.role.id,
        model=prepared.role.model,
        prompt=prepared.run.prompt_snapshot,
        worktree_path=info.worktree_path,
        timeout_seconds=prepared.role.timeout_seconds,
        opencode_agent=prepared.role.opencode_agent,
    )

    try:
        result = await deps.runner.run(
            request,
            on_log=on_log,
            cancel_event=cancel_event,
        )
    except RunnerCancelledError:
        await _stop_task(flusher_task)
        await _stop_task(listener_task)
        await _finalize_cancelled_run(deps, redis, prepared, log_lines)
        return
    except RunnerTimeoutError as exc:
        await _stop_task(flusher_task)
        await _stop_task(listener_task)
        await _finalize_error_run(
            deps,
            redis,
            prepared,
            log_lines,
            reason=f"runner timeout: {exc}",
            exit_code=-1,
        )
        return
    except RunnerError as exc:
        await _stop_task(flusher_task)
        await _stop_task(listener_task)
        await _finalize_error_run(
            deps,
            redis,
            prepared,
            log_lines,
            reason=f"runner error: {exc}",
            exit_code=-1,
        )
        return
    except asyncio.CancelledError:
        await _stop_task(flusher_task)
        await _stop_task(listener_task)
        raise
    except Exception as exc:
        await _stop_task(flusher_task)
        await _stop_task(listener_task)
        await _finalize_error_run(
            deps,
            redis,
            prepared,
            log_lines,
            reason=f"unexpected runner failure: {exc}",
            exit_code=-1,
        )
        return

    await _stop_task(flusher_task)
    await _stop_task(listener_task)
    await _finalize_result_run(deps, redis, prepared, result, log_lines)


async def cleanup_card_worktree(
    ctx: dict[str, Any],
    card_id: str | UUID,
    keep_branch: bool = False,
) -> None:
    """Remove an approved card's worktree, optionally keeping its local branch."""
    deps = _get_deps(ctx)
    resolved_card_id = card_id if isinstance(card_id, UUID) else UUID(str(card_id))
    async with deps.session_factory() as session:
        card = await SqlCardRepository(session).get_by_id(resolved_card_id)
        if card is None:
            return
        project = await SqlProjectRepository(session).get_by_id(card.project_id)
        if project is None:
            return
        slug = project.slug
        code = card.code
        source = project.repo_url

    logger = structlog.get_logger("kumido.worker.cleanup")
    try:
        await deps.worktree_manager.remove_worktree(
            slug,
            code,
            delete_branch=not keep_branch,
            source=source,
        )
    except WorktreeError as exc:
        logger.warning(
            "worker.worktree_cleanup_failed",
            card_id=str(resolved_card_id),
            error=str(exc),
        )
        return
    logger.info(
        "worker.worktree_cleaned",
        card_id=str(resolved_card_id),
        slug=slug,
        card_code=code,
        keep_branch=keep_branch,
    )


async def _prepare_run(
    deps: WorkerDependencies,
    card_id: UUID,
    role_id: str,
) -> _PreparedRun:
    async with deps.session_factory() as session:
        card = await SqlCardRepository(session).get_by_id(card_id)
        if card is None:
            raise CardNotFoundError(card_id)
        project = await SqlProjectRepository(session).get_by_id(card.project_id)
        if project is None:
            raise ProjectNotFoundError(card.project_id)
        role = deps.registry.roles.get(role_id)
        if role is None:
            raise ConfigError(f"Unknown agent role: {role_id!r}")
        previous_handoffs = await SqlHandoffReportRepository(session).list_by_card(card.id)
        prompt = deps.prompt_builder.build(
            card=card,
            role=role,
            previous_handoffs=previous_handoffs,
        )
        runs = SqlAgentRunRepository(session)
        run = await runs.save(
            AgentRun(
                id=uuid4(),
                card_id=card.id,
                role_id=role.id,
                model_used=role.model,
                prompt_snapshot=prompt,
            )
        )
        run.status = AgentRunStatus.RUNNING
        run.started_at = datetime.now(UTC)
        run = await runs.save(run)
        await session.commit()
    return _PreparedRun(card=card, project=project, role=role, run=run)


async def _prepare_worktree(
    manager: WorktreeManager,
    project: Project,
    card: Card,
) -> WorktreeInfo:
    await manager.ensure_repo(
        project.slug,
        project.repo_url,
        default_branch=project.default_branch,
    )
    info = await manager.create_worktree(
        project.slug,
        card.code,
        base_branch=project.default_branch,
    )
    handoff_path = info.worktree_path / ".kumido" / "handoff.json"
    if await asyncio.to_thread(handoff_path.is_file):
        await asyncio.to_thread(handoff_path.unlink)
    return info


async def _attach_worktree(
    deps: WorkerDependencies,
    card: Card,
    info: WorktreeInfo,
) -> Card:
    async with deps.session_factory() as session:
        cards = SqlCardRepository(session)
        stored = await cards.get_by_id(card.id)
        if stored is None:
            return card
        stored.branch_name = info.branch_name
        stored.worktree_path = str(info.worktree_path)
        saved = await cards.save(stored)
        await session.commit()
        return saved


async def _flush_logs_periodically(
    deps: WorkerDependencies,
    run_id: UUID,
    log_lines: list[str],
    log_lock: asyncio.Lock,
) -> None:
    while True:
        await asyncio.sleep(deps.log_flush_interval_seconds)
        await _persist_log_snapshot(deps, run_id, log_lines, log_lock)


async def _persist_log_snapshot(
    deps: WorkerDependencies,
    run_id: UUID,
    log_lines: list[str],
    log_lock: asyncio.Lock,
) -> None:
    async with log_lock:
        snapshot = strip_ansi("".join(log_lines))
    if not snapshot:
        return
    async with deps.session_factory() as session:
        runs = SqlAgentRunRepository(session)
        run = await runs.get_by_id(run_id)
        if run is None or run.status != AgentRunStatus.RUNNING:
            return
        run.log_text = snapshot
        await runs.save(run)
        await session.commit()


async def _listen_for_cancel(
    redis: ArqRedis,
    run_id: UUID,
    cancel_event: asyncio.Event,
) -> None:
    pubsub = redis.pubsub()
    channel = control_channel(run_id)
    await pubsub.subscribe(channel)
    try:
        while not cancel_event.is_set():
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.2)
            if message is not None and message.get("type") == "message":
                cancel_event.set()
                return
            if message is None:
                await asyncio.sleep(0.01)
    finally:
        with suppress(Exception):
            await pubsub.unsubscribe(channel)
        with suppress(Exception):
            await pubsub.aclose()  # type: ignore[no-untyped-call]


async def _stop_task(task: asyncio.Task[Any]) -> None:
    if not task.done():
        task.cancel()
    await asyncio.gather(task, return_exceptions=True)


async def _capture_git_state(
    deps: WorkerDependencies,
    prepared: _PreparedRun,
) -> tuple[str | None, str | None]:
    if prepared.card.worktree_path is None:
        return None, None
    logger = structlog.get_logger("kumido.worker.run")
    commit_sha: str | None = None
    diff_text: str | None = None
    try:
        commit_sha = await deps.worktree_manager.get_head_sha(
            Path(prepared.card.worktree_path)
        )
    except WorktreeError as exc:
        logger.warning(
            "worker.head_sha_failed",
            run_id=str(prepared.run.id),
            error=str(exc),
        )
    try:
        diff_text = await deps.worktree_manager.get_diff(
            prepared.project.slug,
            prepared.card.code,
            base_branch=prepared.project.default_branch,
        )
    except WorktreeError as exc:
        logger.warning(
            "worker.diff_failed",
            run_id=str(prepared.run.id),
            error=str(exc),
        )
    return commit_sha, diff_text


async def _publish_log_line(redis: ArqRedis, run_id: UUID, line: str) -> None:
    await redis.publish(log_channel(run_id), line)


async def _publish_log_eof(redis: ArqRedis, run_id: UUID) -> None:
    await redis.publish(log_channel(run_id), LOG_STREAM_EOF)


async def _persist_run_and_handoff(
    deps: WorkerDependencies,
    prepared: _PreparedRun,
    *,
    status: AgentRunStatus,
    exit_code: int | None,
    log_lines: list[str],
    commit_sha: str | None,
    diff_text: str | None,
    result: AgentRunResult | None = None,
) -> AgentRun:
    async with deps.session_factory() as session:
        runs = SqlAgentRunRepository(session)
        run = await runs.get_by_id(prepared.run.id)
        if run is None:
            run = prepared.run
        run.status = status
        run.exit_code = exit_code
        run.commit_sha = commit_sha
        run.diff_text = diff_text
        run.log_text = strip_ansi("".join(log_lines))
        run.finished_at = datetime.now(UTC)
        saved = await runs.save(run)
        if result is not None and result.handoff is not None:
            await SqlHandoffReportRepository(session).save(
                HandoffReport(
                    id=uuid4(),
                    run_id=saved.id,
                    card_id=prepared.card.id,
                    role_id=prepared.role.id,
                    verdict=result.verdict,
                    payload=result.handoff,
                )
            )
        await session.commit()
        return saved


async def _finalize_result_run(
    deps: WorkerDependencies,
    redis: ArqRedis,
    prepared: _PreparedRun,
    result: AgentRunResult,
    log_lines: list[str],
) -> None:
    logger = structlog.get_logger("kumido.worker.run")
    if result.diagnostic:
        diagnostic_line = strip_ansi(f"[handoff] {result.diagnostic}")
        log_lines.append(f"{diagnostic_line}\n")
        await _publish_log_line(redis, prepared.run.id, diagnostic_line)
    commit_sha, diff_text = await _capture_git_state(deps, prepared)
    status = AgentRunStatus.COMPLETED if result.exit_code == 0 else AgentRunStatus.FAILED
    saved_run = await _persist_run_and_handoff(
        deps,
        prepared,
        status=status,
        exit_code=result.exit_code,
        log_lines=log_lines,
        commit_sha=commit_sha,
        diff_text=diff_text,
        result=result,
    )
    outcome = _outcome_for_result(result)
    logger.info(
        "worker.run_finished",
        run_id=str(saved_run.id),
        card_id=str(prepared.card.id),
        role_id=prepared.role.id,
        status=status.value,
        exit_code=result.exit_code,
        verdict=result.verdict.value,
        outcome=outcome.value,
        duration_seconds=round(result.duration_seconds, 3),
    )
    await _apply_agent_outcome(
        deps,
        redis,
        prepared,
        outcome,
        verdict_value=result.verdict.value,
    )
    await _publish_log_eof(redis, prepared.run.id)


async def _finalize_error_run(
    deps: WorkerDependencies,
    redis: ArqRedis,
    prepared: _PreparedRun,
    log_lines: list[str],
    *,
    reason: str,
    exit_code: int,
) -> None:
    error_line = strip_ansi(f"[error] {reason}")
    log_lines.append(f"{error_line}\n")
    await _publish_log_line(redis, prepared.run.id, error_line)
    commit_sha, diff_text = await _capture_git_state(deps, prepared)
    saved_run = await _persist_run_and_handoff(
        deps,
        prepared,
        status=AgentRunStatus.FAILED,
        exit_code=exit_code,
        log_lines=log_lines,
        commit_sha=commit_sha,
        diff_text=diff_text,
    )
    structlog.get_logger("kumido.worker.run").warning(
        "worker.run_failed",
        run_id=str(saved_run.id),
        card_id=str(prepared.card.id),
        role_id=prepared.role.id,
        exit_code=exit_code,
        reason=reason,
    )
    await _apply_agent_outcome(
        deps,
        redis,
        prepared,
        AgentOutcome.ERROR,
        verdict_value=None,
    )
    await _publish_log_eof(redis, prepared.run.id)


async def _finalize_cancelled_run(
    deps: WorkerDependencies,
    redis: ArqRedis,
    prepared: _PreparedRun,
    log_lines: list[str],
) -> None:
    cancelled_line = "[cancelled] Agent run cancelled."
    log_lines.append(f"{cancelled_line}\n")
    await _publish_log_line(redis, prepared.run.id, cancelled_line)
    commit_sha, diff_text = await _capture_git_state(deps, prepared)
    saved_run = await _persist_run_and_handoff(
        deps,
        prepared,
        status=AgentRunStatus.CANCELLED,
        exit_code=-1,
        log_lines=log_lines,
        commit_sha=commit_sha,
        diff_text=diff_text,
    )
    async with deps.session_factory() as session:
        await SqlAuditEventRepository(session).record(
            AuditEvent(
                id=uuid4(),
                card_id=prepared.card.id,
                actor="system",
                event_type="run.cancelled",
                metadata={
                    "run_id": str(saved_run.id),
                    "role_id": prepared.role.id,
                    "reason": "control_signal",
                },
            )
        )
        await session.commit()
    structlog.get_logger("kumido.worker.run").info(
        "worker.run_cancelled",
        run_id=str(saved_run.id),
        card_id=str(prepared.card.id),
        role_id=prepared.role.id,
    )
    await _publish_log_eof(redis, prepared.run.id)


async def _apply_agent_outcome(
    deps: WorkerDependencies,
    redis: ArqRedis,
    prepared: _PreparedRun,
    outcome: AgentOutcome,
    *,
    verdict_value: str | None,
) -> None:
    logger = structlog.get_logger("kumido.worker.run")
    next_agent: str | None = None
    next_card_id: UUID | None = None
    async with deps.session_factory() as session:
        cards = SqlCardRepository(session)
        audits = SqlAuditEventRepository(session)
        card = await cards.get_by_id(prepared.card.id)
        if card is None:
            return
        previous_column = card.column_id
        state_machine = deps.state_machine_for(prepared.project.workflow_name)
        try:
            decision = state_machine.transition_on_outcome(card, outcome)
        except (CardBlockedError, InvalidTransitionError) as exc:
            logger.warning(
                "worker.transition_failed",
                card_id=str(card.id),
                run_id=str(prepared.run.id),
                outcome=outcome.value,
                error=str(exc),
            )
            return
        decision.apply_to(card)
        saved_card = await cards.save(card)
        metadata: dict[str, Any] = {
            "from": previous_column,
            "to": saved_card.column_id,
            "code": saved_card.code,
            "run_id": str(prepared.run.id),
            "role_id": prepared.role.id,
            "outcome": outcome.value,
            "retry_count": saved_card.retry_count,
            "is_blocked": saved_card.is_blocked,
        }
        if verdict_value is not None:
            metadata["verdict"] = verdict_value
        await audits.record(
            AuditEvent(
                id=uuid4(),
                card_id=saved_card.id,
                actor=f"agent:{prepared.role.id}",
                event_type="card.moved",
                metadata=metadata,
            )
        )
        if decision.card_blocked:
            await audits.record(
                AuditEvent(
                    id=uuid4(),
                    card_id=saved_card.id,
                    actor="system",
                    event_type="card.blocked",
                    metadata={
                        "reason": "max_retries_exhausted",
                        "run_id": str(prepared.run.id),
                        "role_id": prepared.role.id,
                        "retry_count": saved_card.retry_count,
                        "code": saved_card.code,
                    },
                )
            )
        await session.commit()
        next_agent = decision.trigger_agent
        next_card_id = saved_card.id

    if next_agent is not None and next_card_id is not None:
        await ArqJobQueue(redis).enqueue_agent_run(next_card_id, next_agent)
        logger.info(
            "worker.next_run_enqueued",
            card_id=str(next_card_id),
            role_id=next_agent,
        )


def _outcome_for_result(result: AgentRunResult) -> AgentOutcome:
    if result.exit_code != 0:
        return AgentOutcome.ERROR
    return _VERDICT_OUTCOMES[result.verdict]


def _get_deps(ctx: dict[str, Any]) -> WorkerDependencies:
    deps = ctx.get("deps")
    if not isinstance(deps, WorkerDependencies):
        raise RuntimeError("Worker context is missing WorkerDependencies")
    return deps


def _get_redis(ctx: dict[str, Any]) -> ArqRedis:
    redis = ctx.get("redis")
    if not isinstance(redis, ArqRedis):
        raise RuntimeError("Worker context is missing the ARQ Redis pool")
    return redis
