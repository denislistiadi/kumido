"""Agent run cancellation and live SSE log endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette import EventSourceResponse

from src.application import CancelRunUseCase
from src.domain.errors import RunNotFoundError
from src.infrastructure.db.repositories import SqlAgentRunRepository
from src.interfaces.api.auth import require_admin
from src.interfaces.api.deps import (
    ApiState,
    get_api_state,
    get_cancel_run_use_case,
    get_session,
)
from src.interfaces.api.schemas import AgentRunResponse, run_response
from src.interfaces.api.sse import run_log_stream_response

router = APIRouter(
    prefix="/api/runs",
    tags=["runs"],
    dependencies=[Depends(require_admin)],
)


@router.post("/{run_id}/cancel", response_model=AgentRunResponse)
async def cancel_run(
    run_id: UUID,
    use_case: Annotated[CancelRunUseCase, Depends(get_cancel_run_use_case)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AgentRunResponse:
    """Request cancellation of a pending or running agent run."""
    run = await use_case.execute(run_id)
    await session.commit()
    return run_response(run)


@router.get(
    "/{run_id}/stream",
    response_class=EventSourceResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
)
async def stream_run_logs(
    run_id: UUID,
    state: Annotated[ApiState, Depends(get_api_state)],
) -> EventSourceResponse:
    """Replay historical run logs and stream live updates until completion."""
    async with state.session_factory() as session:
        run = await SqlAgentRunRepository(session).get_by_id(run_id)
    if run is None:
        raise RunNotFoundError(run_id)
    return run_log_stream_response(run_id, state)
