"""Request cancellation of a pending or running agent run."""

from uuid import UUID, uuid4

from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.audit_event import AuditEvent
from src.domain.errors import RunNotCancellableError, RunNotFoundError
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import AgentRunRepository, AuditEventRepository

_CANCELLABLE_STATUSES = (AgentRunStatus.PENDING, AgentRunStatus.RUNNING)


class CancelRunUseCase:
    """Publish a cancellation signal for an active agent run."""

    def __init__(
        self,
        runs: AgentRunRepository,
        audit_events: AuditEventRepository,
        queue: JobQueue,
    ) -> None:
        self._runs = runs
        self._audit_events = audit_events
        self._queue = queue

    async def execute(self, run_id: UUID) -> AgentRun:
        run = await self._runs.get_by_id(run_id)
        if run is None:
            raise RunNotFoundError(run_id)
        if run.status not in _CANCELLABLE_STATUSES:
            raise RunNotCancellableError(run_id, run.status.value)

        await self._queue.request_cancel(run.id)
        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=run.card_id,
                actor="human",
                event_type="run.cancel_requested",
                metadata={
                    "run_id": str(run.id),
                    "role_id": run.role_id,
                    "status": run.status.value,
                },
            )
        )
        return run
