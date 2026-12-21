"""Move a card through a manual workflow transition and enqueue its next agent."""

from uuid import UUID, uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.errors import CardNotFoundError
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import AuditEventRepository, CardRepository
from src.domain.state_machine import WorkflowStateMachine


class MoveCardUseCase:
    """Validate and persist a manual card move."""

    def __init__(
        self,
        cards: CardRepository,
        audit_events: AuditEventRepository,
        queue: JobQueue,
        state_machine: WorkflowStateMachine,
    ) -> None:
        self._cards = cards
        self._audit_events = audit_events
        self._queue = queue
        self._state_machine = state_machine

    async def execute(self, card_id: UUID, target_column: str) -> Card:
        card = await self._cards.get_by_id(card_id)
        if card is None:
            raise CardNotFoundError(card_id)

        previous_column = card.column_id
        decision = self._state_machine.transition(card, target_column)
        decision.apply_to(card)
        saved = await self._cards.save(card)

        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=saved.id,
                actor="human",
                event_type="card.moved",
                metadata={
                    "from": previous_column,
                    "to": saved.column_id,
                    "code": saved.code,
                    "retry_count": saved.retry_count,
                    "is_blocked": saved.is_blocked,
                    "recovered": decision.clears_block,
                    "trigger_agent": decision.trigger_agent,
                },
            )
        )
        if decision.trigger_agent is not None:
            await self._queue.enqueue_agent_run(saved.id, decision.trigger_agent)
        return saved
