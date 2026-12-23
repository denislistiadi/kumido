"""Card REST endpoints backed by repositories and application use cases."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.application import ApproveCardUseCase, CreateCardUseCase, MoveCardUseCase
from src.domain.approval import ApproveMode
from src.domain.errors import CardNotFoundError, ProjectNotFoundError
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import (
    AgentRunRepository,
    AuditEventRepository,
    CardRepository,
    HandoffReportRepository,
    ProjectRepository,
)
from src.infrastructure.git.worktree_manager import GitWorktreeManager
from src.interfaces.api.auth import require_admin
from src.interfaces.api.deps import (
    ApiState,
    get_agent_run_repository,
    get_api_state,
    get_audit_event_repository,
    get_card_repository,
    get_handoff_report_repository,
    get_job_queue,
    get_project_repository,
    get_session,
    get_worktree_manager,
)
from src.interfaces.api.schemas import (
    ApproveCardRequest,
    CardDetailResponse,
    CardDiffResponse,
    CardResponse,
    CardSummaryResponse,
    CreateCardRequest,
    MoveCardRequest,
    card_detail_response,
    card_diff_response,
    card_response,
    card_summary_response,
)

router = APIRouter(
    prefix="/api/cards",
    tags=["cards"],
    dependencies=[Depends(require_admin)],
)


@router.post("", response_model=CardResponse, status_code=status.HTTP_201_CREATED)
async def create_card(
    payload: CreateCardRequest,
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    cards: Annotated[CardRepository, Depends(get_card_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    state: Annotated[ApiState, Depends(get_api_state)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CardResponse:
    """Create a card in its project's workflow initial column."""
    project = await projects.get_by_id(payload.project_id)
    if project is None:
        raise ProjectNotFoundError(payload.project_id)
    use_case = CreateCardUseCase(
        projects,
        cards,
        audit_events,
        state.state_machine_for(project.workflow_name),
    )
    card = await use_case.execute(
        payload.project_id,
        payload.title,
        payload.brief,
        payload.acceptance_criteria,
    )
    await session.commit()
    return card_response(card)


@router.get("", response_model=list[CardSummaryResponse])
async def list_cards(
    project_id: UUID,
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    cards: Annotated[CardRepository, Depends(get_card_repository)],
    runs: Annotated[AgentRunRepository, Depends(get_agent_run_repository)],
) -> list[CardSummaryResponse]:
    """List cards for a project with their latest run summary."""
    project = await projects.get_by_id(project_id)
    if project is None:
        raise ProjectNotFoundError(project_id)
    responses: list[CardSummaryResponse] = []
    for card in await cards.list_by_project(project_id):
        card_runs = await runs.list_by_card(card.id)
        latest_run = card_runs[-1] if card_runs else None
        responses.append(card_summary_response(card, latest_run))
    return responses


@router.get("/{card_id}", response_model=CardDetailResponse)
async def get_card(
    card_id: UUID,
    cards: Annotated[CardRepository, Depends(get_card_repository)],
    runs: Annotated[AgentRunRepository, Depends(get_agent_run_repository)],
    handoffs: Annotated[
        HandoffReportRepository, Depends(get_handoff_report_repository)
    ],
) -> CardDetailResponse:
    """Return a card with its run and handoff history."""
    card = await cards.get_by_id(card_id)
    if card is None:
        raise CardNotFoundError(card_id)
    card_runs = await runs.list_by_card(card.id)
    reports = await handoffs.list_by_card(card.id)
    return card_detail_response(card, card_runs, reports)


@router.post("/{card_id}/move", response_model=CardResponse)
async def move_card(
    card_id: UUID,
    payload: MoveCardRequest,
    cards: Annotated[CardRepository, Depends(get_card_repository)],
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    queue: Annotated[JobQueue, Depends(get_job_queue)],
    state: Annotated[ApiState, Depends(get_api_state)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CardResponse:
    """Move a card through a validated manual workflow transition."""
    card = await cards.get_by_id(card_id)
    if card is None:
        raise CardNotFoundError(card_id)
    project = await projects.get_by_id(card.project_id)
    if project is None:
        raise ProjectNotFoundError(card.project_id)
    use_case = MoveCardUseCase(
        cards,
        audit_events,
        queue,
        state.state_machine_for(project.workflow_name),
    )
    saved = await use_case.execute(card_id, payload.column_id)
    await session.commit()
    return card_response(saved)


@router.get("/{card_id}/diff", response_model=CardDiffResponse)
async def get_card_diff(
    card_id: UUID,
    cards: Annotated[CardRepository, Depends(get_card_repository)],
    runs: Annotated[AgentRunRepository, Depends(get_agent_run_repository)],
) -> CardDiffResponse:
    """Return the latest diff snapshot stored in PostgreSQL for a card."""
    card = await cards.get_by_id(card_id)
    if card is None:
        raise CardNotFoundError(card_id)
    return card_diff_response(card, await runs.list_by_card(card.id))


@router.post("/{card_id}/approve", response_model=CardResponse)
async def approve_card(
    card_id: UUID,
    cards: Annotated[CardRepository, Depends(get_card_repository)],
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    queue: Annotated[JobQueue, Depends(get_job_queue)],
    state: Annotated[ApiState, Depends(get_api_state)],
    session: Annotated[AsyncSession, Depends(get_session)],
    worktree_manager: Annotated[
        GitWorktreeManager, Depends(get_worktree_manager)
    ],
    payload: ApproveCardRequest | None = None,
) -> CardResponse:
    """Approve a ready card into done, keeping or merging its local branch."""
    card = await cards.get_by_id(card_id)
    if card is None:
        raise CardNotFoundError(card_id)
    project = await projects.get_by_id(card.project_id)
    if project is None:
        raise ProjectNotFoundError(card.project_id)
    use_case = ApproveCardUseCase(
        cards,
        projects,
        audit_events,
        queue,
        state.state_machine_for(project.workflow_name),
        worktree_manager,
    )
    approved = await use_case.execute(
        card_id,
        mode=payload.mode if payload is not None else ApproveMode.KEEP_BRANCH,
    )
    await session.commit()
    return card_response(approved)
