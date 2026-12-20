"""Approve a card on a manual pre-done column and schedule worktree cleanup."""

from uuid import UUID, uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.errors import CardNotFoundError
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import AuditEventRepository, CardRepository
from src.domain.state_machine import WorkflowStateMachine


class ApproveCardUseCase:
    """Move an approved manual card to done without touching git in-process."""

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

    async def execute(self, card_id: UUID) -> Card:
        card = await self._cards.get_by_id(card_id)
        if card is None:
            raise CardNotFoundError(card_id)

        previous_column = card.column_id
        decision = self._state_machine.transition(card, "done")
        decision.apply_to(card)
        saved = await self._cards.save(card)

        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=saved.id,
                actor="human",
                event_type="card.approved",
                metadata={
                    "from": previous_column,
                    "to": saved.column_id,
                    "code": saved.code,
                },
            )
        )
        if saved.worktree_path is not None or saved.branch_name is not None:
            await self._queue.enqueue_worktree_cleanup(saved.id)
        return saved
