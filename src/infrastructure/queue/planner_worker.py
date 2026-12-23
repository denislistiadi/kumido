"""ARQ planner job: read-only repo inspection, live logs, and plan validation."""

import asyncio
import time
from contextlib import suppress
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

import structlog
from arq.connections import ArqRedis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.domain.agents import AgentRoleDefinition
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.plan import Plan, PlanDraftCard, PlanStatus
from src.domain.entities.project import Project
from src.domain.errors import (
    ConfigError,
    RunnerCancelledError,
    RunnerError,
    RunnerTimeoutError,
    WorktreeError,
)
from src.domain.plan import PlannerPlanPayload
from src.domain.ports.runner import AgentRunRequest, AgentRunResult
from src.infrastructure.db.mappers import apply_plan, plan_to_domain
from src.infrastructure.db.models import PlanModel
from src.infrastructure.db.repositories import (
    SqlAuditEventRepository,
    SqlPlanRepository,
    SqlProjectRepository,
)
from src.infrastructure.log_sanitize import append_log_line, strip_ansi
from src.infrastructure.queue.arq_queue import (
    LOG_STREAM_EOF,
    plan_log_channel,
)
from src.infrastructure.queue.planner_prompt_builder import PlannerPromptBuilder

if TYPE_CHECKING:
    from src.infrastructure.queue.worker import WorkerDependencies

PLANNER_ROLE_ID = "planner"
logger = structlog.get_logger("kumido.worker.planner")


async def execute_planner_job(
    deps: "WorkerDependencies",
    redis: ArqRedis,
    plan_id: UUID,
) -> None:
    """Run the planner role in a detached worktree and persist its outcome."""
    prepared = await _prepare_plan(deps, plan_id)
    if prepared is None:
        return
    plan, project, role = prepared
    key = f"plan-{plan.id.hex[:16]}"
    log_lines: list[str] = []
    log_lock = asyncio.Lock()
    prompt = PlannerPromptBuilder().build(plan=plan, role=role)
    started_at = time.monotonic()
    result: AgentRunResult | None = None

    async def publish(line: str) -> None:
        await redis.publish(plan_log_channel(plan.id), line)

    async def on_log(line: str) -> None:
        clean_line = append_log_line(log_lines, line)
        await publish(clean_line)

    try:
        await deps.worktree_manager.ensure_repo(
            project.slug,
            project.repo_url,
            default_branch=project.default_branch,
        )
        worktree_path = await deps.worktree_manager.create_inspection_worktree(
            project.slug,
            key,
            source=project.repo_url,
            default_branch=project.default_branch,
        )
    except (WorktreeError, ConfigError) as exc:
        await _best_effort_cleanup(deps, project.slug, key, project.repo_url)
        await _finalize_failure(
            deps,
            redis,
            plan,
            log_lines,
            log_lock,
            f"Planner worktree setup failed: {exc}",
            role_id=role.id,
            model_used=role.model,
            prompt_snapshot=prompt,
            exit_code=-1,
            duration_seconds=round(time.monotonic() - started_at, 3),
        )
        return

    request = AgentRunRequest(
        role_id=role.id,
        model=role.model,
        prompt=prompt,
        worktree_path=worktree_path,
        timeout_seconds=role.timeout_seconds,
        require_handoff=False,
        opencode_agent=role.opencode_agent,
    )
    flusher = asyncio.create_task(
        _flush_plan_logs(deps, plan.id, log_lines, log_lock)
    )
    payload: PlannerPlanPayload | None = None
    failure: str | None = None
    try:
        result = await deps.runner.run(
            request,
            on_log=on_log,
            cancel_event=asyncio.Event(),
        )
        if result.exit_code != 0:
            failure = f"Planner exited with code {result.exit_code}"
        else:
            payload, failure = await _load_plan_payload(worktree_path)
    except RunnerTimeoutError as exc:
        failure = f"Planner timed out: {exc}"
    except RunnerCancelledError as exc:
        failure = f"Planner run cancelled: {exc}"
    except RunnerError as exc:
        failure = f"Planner runner error: {exc}"
    except asyncio.CancelledError:
        failure = "Planner job cancelled"
    except Exception as exc:
        failure = f"Unexpected planner failure: {exc}"
    finally:
        await _stop_flusher(flusher)
        try:
            await deps.worktree_manager.remove_inspection_worktree(
                project.slug,
                key,
                source=project.repo_url,
            )
        except WorktreeError as exc:
            logger.warning(
                "worker.planner_worktree_cleanup_failed",
                plan_id=str(plan.id),
                error=str(exc),
            )

    duration_seconds = (
        round(result.duration_seconds, 3)
        if result is not None
        else round(time.monotonic() - started_at, 3)
    )
    exit_code = result.exit_code if result is not None else -1
    if payload is not None:
        await _finalize_success(
            deps,
            redis,
            plan,
            payload,
            log_lines,
            log_lock,
            role_id=role.id,
            model_used=role.model,
            prompt_snapshot=prompt,
            exit_code=exit_code,
            duration_seconds=duration_seconds,
        )
    else:
        await _finalize_failure(
            deps,
            redis,
            plan,
            log_lines,
            log_lock,
            failure or "Planner did not produce a valid plan",
            role_id=role.id,
            model_used=role.model,
            prompt_snapshot=prompt,
            exit_code=exit_code,
            duration_seconds=duration_seconds,
        )


async def _prepare_plan(
    deps: "WorkerDependencies",
    plan_id: UUID,
) -> tuple[Plan, Project, AgentRoleDefinition] | None:
    """Load the plan, project, and configured planner role."""
    async with deps.session_factory() as session:
        plan = await SqlPlanRepository(session).get_by_id(plan_id)
        if plan is None:
            logger.warning("worker.planner_missing", plan_id=str(plan_id))
            return None
        if plan.status is not PlanStatus.DRAFTING:
            logger.info(
                "worker.planner_skipped",
                plan_id=str(plan_id),
                status=plan.status.value,
            )
            return None
        project = await SqlProjectRepository(session).get_by_id(plan.project_id)
        if project is None:
            await _finalize_failure(
                deps,
                None,
                plan,
                [],
                asyncio.Lock(),
                f"Project not found: {plan.project_id}",
            )
            return None
    role = deps.registry.roles.get(PLANNER_ROLE_ID)
    if role is None:
        await _finalize_failure(
            deps,
            None,
            plan,
            [],
            asyncio.Lock(),
            f"Unknown agent role: {PLANNER_ROLE_ID!r}",
        )
        return None
    return plan, project, role


async def _load_plan_payload(
    worktree_path: Path,
) -> tuple[PlannerPlanPayload | None, str | None]:
    plan_path = worktree_path / ".kumido" / "plan.json"
    if not await asyncio.to_thread(plan_path.is_file):
        return None, "Planner did not write .kumido/plan.json"
    try:
        raw = await asyncio.to_thread(plan_path.read_text, encoding="utf-8")
    except OSError as exc:
        return None, f"Unable to read .kumido/plan.json: {exc}"
    try:
        return PlannerPlanPayload.model_validate_json(raw), None
    except ValueError as exc:
        return None, f"Invalid .kumido/plan.json: {exc}"


def _drafts_from_payload(payload: PlannerPlanPayload) -> list[PlanDraftCard]:
    ordered = sorted(
        enumerate(payload.tasks),
        key=lambda item: (item[1].order, item[0]),
    )
    return [
        PlanDraftCard(
            id=uuid4(),
            title=task.title,
            brief=task.brief,
            acceptance_criteria=list(task.acceptance_criteria),
            target_files=list(task.target_files),
            selected=True,
            order=index,
        )
        for index, (_, task) in enumerate(ordered, start=1)
    ]


async def _finalize_success(
    deps: "WorkerDependencies",
    redis: ArqRedis,
    plan: Plan,
    payload: PlannerPlanPayload,
    log_lines: list[str],
    log_lock: asyncio.Lock,
    *,
    role_id: str,
    model_used: str,
    prompt_snapshot: str,
    exit_code: int,
    duration_seconds: float,
) -> None:
    drafts = _drafts_from_payload(payload)
    async with log_lock:
        log_snapshot = strip_ansi("".join(log_lines))
    async with deps.session_factory() as session:
        plans = SqlPlanRepository(session)
        current = await plans.get_for_update(plan.id)
        if current is None or current.status is not PlanStatus.DRAFTING:
            return
        current.status = PlanStatus.READY_FOR_REVIEW
        current.summary = payload.summary
        current.draft_cards = drafts
        current.error_message = None
        current.log_text = log_snapshot
        saved = await plans.save(current)
        await SqlAuditEventRepository(session).record(
            AuditEvent(
                id=uuid4(),
                card_id=None,
                actor=f"agent:{PLANNER_ROLE_ID}",
                event_type="plan.generated",
                metadata={
                    "plan_id": str(saved.id),
                    "role_id": role_id,
                    "model_used": model_used,
                    "prompt_snapshot": prompt_snapshot,
                    "revision_count": saved.revision_count,
                    "task_count": len(drafts),
                    "status": saved.status.value,
                    "exit_code": exit_code,
                    "duration_seconds": duration_seconds,
                    "commit_sha": None,
                },
            )
        )
        await session.commit()
    await redis.publish(plan_log_channel(plan.id), LOG_STREAM_EOF)
    logger.info(
        "worker.planner_ready",
        plan_id=str(plan.id),
        revision_count=plan.revision_count,
        task_count=len(drafts),
    )


async def _finalize_failure(
    deps: "WorkerDependencies",
    redis: ArqRedis | None,
    plan: Plan,
    log_lines: list[str],
    log_lock: asyncio.Lock,
    message: str,
    *,
    role_id: str | None = None,
    model_used: str | None = None,
    prompt_snapshot: str | None = None,
    exit_code: int | None = None,
    duration_seconds: float | None = None,
) -> None:
    error_line = strip_ansi(f"[error] {message}")
    log_lines.append(f"{error_line}\n")
    if redis is not None:
        with suppress(Exception):
            await redis.publish(plan_log_channel(plan.id), error_line)
    async with log_lock:
        log_snapshot = strip_ansi("".join(log_lines))
    async with deps.session_factory() as session:
        plans = SqlPlanRepository(session)
        current = await plans.get_for_update(plan.id)
        if current is None or current.status is not PlanStatus.DRAFTING:
            return
        current.status = PlanStatus.FAILED
        current.error_message = message
        current.log_text = log_snapshot
        saved = await plans.save(current)
        metadata: dict[str, object] = {
            "plan_id": str(saved.id),
            "revision_count": saved.revision_count,
            "status": saved.status.value,
            "error": message,
        }
        if role_id is not None:
            metadata["role_id"] = role_id
        if model_used is not None:
            metadata["model_used"] = model_used
        if prompt_snapshot is not None:
            metadata["prompt_snapshot"] = prompt_snapshot
        if exit_code is not None:
            metadata["exit_code"] = exit_code
        if duration_seconds is not None:
            metadata["duration_seconds"] = duration_seconds
        if role_id is not None:
            metadata["commit_sha"] = None
        await SqlAuditEventRepository(session).record(
            AuditEvent(
                id=uuid4(),
                card_id=None,
                actor=f"agent:{PLANNER_ROLE_ID}",
                event_type="plan.failed",
                metadata=metadata,
            )
        )
        await session.commit()
    if redis is not None:
        with suppress(Exception):
            await redis.publish(plan_log_channel(plan.id), LOG_STREAM_EOF)
    logger.warning(
        "worker.planner_failed",
        plan_id=str(plan.id),
        error=message,
    )


async def _flush_plan_logs(
    deps: "WorkerDependencies",
    plan_id: UUID,
    log_lines: list[str],
    log_lock: asyncio.Lock,
) -> None:
    while True:
        await asyncio.sleep(deps.log_flush_interval_seconds)
        async with log_lock:
            snapshot = strip_ansi("".join(log_lines))
        if not snapshot:
            continue
        async with deps.session_factory() as session:
            plans = SqlPlanRepository(session)
            plan = await plans.get_by_id(plan_id)
            if plan is None or plan.status is not PlanStatus.DRAFTING:
                return
            plan.log_text = snapshot
            await plans.save(plan)
            await session.commit()


async def _stop_flusher(task: asyncio.Task[None]) -> None:
    if not task.done():
        task.cancel()
    await asyncio.gather(task, return_exceptions=True)


async def _best_effort_cleanup(
    deps: "WorkerDependencies",
    slug: str,
    key: str,
    source: str,
) -> None:
    with suppress(WorktreeError):
        await deps.worktree_manager.remove_inspection_worktree(
            slug,
            key,
            source=source,
        )


async def recover_orphaned_plans(
    session_factory: async_sessionmaker[AsyncSession],
) -> int:
    """Mark plans left in DRAFTING by a previous worker process as FAILED."""
    recovered = 0
    async with session_factory() as session:
        models = await session.scalars(
            select(PlanModel).where(PlanModel.status == PlanStatus.DRAFTING.value)
        )
        for model in models.all():
            plan = plan_to_domain(model)
            plan.status = PlanStatus.FAILED
            plan.error_message = "Planner worker restarted before completion"
            apply_plan(plan, model)
            recovered += 1
        await session.commit()
    if recovered:
        logger.warning("worker.orphaned_plans_recovered", count=recovered)
    return recovered
