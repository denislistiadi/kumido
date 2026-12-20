"""Create a card with an atomically allocated project card code."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.errors import InvalidInputError, ProjectNotFoundError
from src.domain.ports.repositories import (
    AuditEventRepository,
    CardRepository,
    ProjectRepository,
)
from src.domain.state_machine import WorkflowStateMachine


class CreateCardUseCase:
    """Add a card to a project's workflow initial column."""

    def __init__(
        self,
        projects: ProjectRepository,
        cards: CardRepository,
        audit_events: AuditEventRepository,
        state_machine: WorkflowStateMachine,
    ) -> None:
        self._projects = projects
        self._cards = cards
        self._audit_events = audit_events
        self._state_machine = state_machine

    async def execute(
        self,
        project_id: UUID,
        title: str,
        brief: str,
        acceptance_criteria: Sequence[str] | None = None,
    ) -> Card:
        normalized_title = title.strip()
        normalized_brief = brief.strip()
        if not normalized_title:
            raise InvalidInputError("Card title must not be blank")
        if not normalized_brief:
            raise InvalidInputError("Card brief must not be blank")

        project = await self._projects.get_by_id(project_id)
        if project is None:
            raise ProjectNotFoundError(project_id)

        criteria = [
            item.strip()
            for item in (acceptance_criteria or [])
            if item.strip()
        ]
        code = await self._cards.next_card_code(project.id)
        card = Card(
            id=uuid4(),
            project_id=project.id,
            code=code,
            title=normalized_title,
            brief=normalized_brief,
            acceptance_criteria=criteria,
            column_id=self._state_machine.initial_column_id,
        )
        saved = await self._cards.save(card)
        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=saved.id,
                actor="human",
                event_type="card.created",
                metadata={
                    "code": saved.code,
                    "column_id": saved.column_id,
                    "project_id": str(project.id),
                },
            )
        )
        return saved
