"""AI planner REST endpoints for drafting, review, revision, and approval."""

from typing import Annotated
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette import EventSourceResponse

from src.application import (
    ApprovePlanUseCase,
    CreatePlanUseCase,
    DiscardPlanUseCase,
    RevisePlanUseCase,
    UpdatePlanDraftUseCase,
)
from src.domain.entities.plan import PlanDraftCard
from src.domain.errors import PlanNotFoundError, ProjectNotFoundError
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import (
    AuditEventRepository,
    CardRepository,
    PlanRepository,
    ProjectRepository,
)
from src.infrastructure.db.repositories import SqlPlanRepository
from src.interfaces.api.auth import require_admin
from src.interfaces.api.deps import (
    ApiState,
    get_api_state,
    get_audit_event_repository,
    get_card_repository,
    get_job_queue,
    get_plan_repository,
    get_project_repository,
    get_session,
)
from src.interfaces.api.schemas import (
    CardResponse,
    CreatePlanRequest,
    PatchPlanRequest,
    PlanResponse,
    RevisePlanRequest,
    card_response,
    plan_response,
)
from src.interfaces.api.sse import plan_event_stream_response

router = APIRouter(
    prefix="/api",
    tags=["plans"],
    dependencies=[Depends(require_admin)],
)


@router.post(
    "/projects/{project_id}/plans",
    response_model=PlanResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_plan(
    project_id: UUID,
    payload: CreatePlanRequest,
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    plans: Annotated[PlanRepository, Depends(get_plan_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    queue: Annotated[JobQueue, Depends(get_job_queue)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlanResponse:
    """Create a DRAFTING plan and enqueue the read-only planner worker."""
    use_case = CreatePlanUseCase(projects, plans, audit_events, queue)
    plan = await use_case.execute(project_id, payload.prompt, enqueue=False)
    await session.commit()
    await queue.enqueue_planner_run(plan.id)
    return plan_response(plan)


@router.get(
    "/projects/{project_id}/plans",
    response_model=list[PlanResponse],
)
async def list_plans(
    project_id: UUID,
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    plans: Annotated[PlanRepository, Depends(get_plan_repository)],
) -> list[PlanResponse]:
    """List AI planner plans for a project, newest first."""
    project = await projects.get_by_id(project_id)
    if project is None:
        raise ProjectNotFoundError(project_id)
    return [plan_response(plan) for plan in await plans.list_by_project(project_id)]


@router.get("/plans/{plan_id}", response_model=PlanResponse)
async def get_plan(
    plan_id: UUID,
    plans: Annotated[PlanRepository, Depends(get_plan_repository)],
) -> PlanResponse:
    """Return a plan with its draft cards and persisted planner log."""
    plan = await plans.get_by_id(plan_id)
    if plan is None:
        raise PlanNotFoundError(plan_id)
    return plan_response(plan)


@router.get(
    "/plans/{plan_id}/events",
    response_class=EventSourceResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream_plan_logs(
    plan_id: UUID,
    state: Annotated[ApiState, Depends(get_api_state)],
) -> EventSourceResponse:
    """Replay planner logs, stream live output, and emit a terminal status."""
    async with state.session_factory() as session:
        plan = await SqlPlanRepository(session).get_by_id(plan_id)
    if plan is None:
        raise PlanNotFoundError(plan_id)
    return plan_event_stream_response(plan_id, state)


@router.patch("/plans/{plan_id}", response_model=PlanResponse)
async def update_plan(
    plan_id: UUID,
    payload: PatchPlanRequest,
    plans: Annotated[PlanRepository, Depends(get_plan_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlanResponse:
    """Persist manual edits to draft cards while the plan awaits review."""
    drafts = [
        PlanDraftCard(
            id=item.id if item.id is not None else uuid4(),
            title=item.title,
            brief=item.brief,
            acceptance_criteria=list(item.acceptance_criteria),
            target_files=list(item.target_files),
            selected=item.selected,
            order=item.order,
        )
        for item in payload.draft_cards
    ]
    use_case = UpdatePlanDraftUseCase(plans, audit_events)
    plan = await use_case.execute(plan_id, drafts)
    await session.commit()
    return plan_response(plan)


@router.post("/plans/{plan_id}/revise", response_model=PlanResponse)
async def revise_plan(
    plan_id: UUID,
    payload: RevisePlanRequest,
    plans: Annotated[PlanRepository, Depends(get_plan_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    queue: Annotated[JobQueue, Depends(get_job_queue)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlanResponse:
    """Request a contextual planner revision or retry a failed plan."""
    use_case = RevisePlanUseCase(plans, audit_events, queue)
    plan = await use_case.execute(plan_id, payload.feedback, enqueue=False)
    await session.commit()
    await queue.enqueue_planner_run(plan.id)
    return plan_response(plan)


@router.post("/plans/{plan_id}/approve", response_model=list[CardResponse])
async def approve_plan(
    plan_id: UUID,
    plans: Annotated[PlanRepository, Depends(get_plan_repository)],
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    cards: Annotated[CardRepository, Depends(get_card_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    state: Annotated[ApiState, Depends(get_api_state)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[CardResponse]:
    """Atomically convert selected draft cards into backlog cards."""
    plan = await plans.get_by_id(plan_id)
    if plan is None:
        raise PlanNotFoundError(plan_id)
    project = await projects.get_by_id(plan.project_id)
    if project is None:
        raise ProjectNotFoundError(plan.project_id)
    use_case = ApprovePlanUseCase(
        plans,
        cards,
        audit_events,
        state.state_machine_for(project.workflow_name),
    )
    created = await use_case.execute(plan_id, project)
    await session.commit()
    return [card_response(card) for card in created]


@router.post("/plans/{plan_id}/discard", response_model=PlanResponse)
async def discard_plan(
    plan_id: UUID,
    plans: Annotated[PlanRepository, Depends(get_plan_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlanResponse:
    """Discard a reviewable or failed plan."""
    use_case = DiscardPlanUseCase(plans, audit_events)
    plan = await use_case.execute(plan_id)
    await session.commit()
    return plan_response(plan)
