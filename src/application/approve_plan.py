"""Approve a reviewed plan and create its selected cards in the initial column."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.entities.plan import PlanStatus
from src.domain.entities.project import Project
from src.domain.errors import (
    InvalidInputError,
    PlanNotFoundError,
    PlanSelectionError,
    PlanStateError,
)
from src.domain.ports.repositories import (
    AuditEventRepository,
    CardRepository,
    PlanRepository,
)
from src.domain.state_machine import WorkflowStateMachine


class ApprovePlanUseCase:
    """Convert selected draft tasks into backlog cards atomically."""

    def __init__(
        self,
        plans: PlanRepository,
        cards: CardRepository,
        audit_events: AuditEventRepository,
        state_machine: WorkflowStateMachine,
    ) -> None:
        self._plans = plans
        self._cards = cards
        self._audit_events = audit_events
        self._state_machine = state_machine

    async def execute(self, plan_id: UUID, project: Project) -> list[Card]:
        plan = await self._plans.get_for_update(plan_id)
        if plan is None:
            raise PlanNotFoundError(plan_id)
        if plan.status is not PlanStatus.READY_FOR_REVIEW:
            raise PlanStateError(plan.id, plan.status.value, "be approved")

        selected = sorted(
            (draft for draft in plan.draft_cards if draft.selected),
            key=lambda draft: draft.order,
        )
        if not selected:
            raise PlanSelectionError(
                "Select at least one draft card before approving the plan"
            )

        created: list[Card] = []
        normalized: list[tuple[UUID, str, str, list[str]]] = []
        for draft in selected:
            title = draft.title.strip()
            brief = draft.brief.strip()
            if not title or not brief:
                raise InvalidInputError("Selected draft cards need a title and brief")
            normalized.append(
                (
                    draft.id,
                    title,
                    brief,
                    [item.strip() for item in draft.acceptance_criteria if item.strip()],
                )
            )

        # Cards created in one transaction share PostgreSQL's now() timestamp,
        # so assign distinct ascending timestamps to preserve draft order in lists.
        base_time = datetime.now(UTC)
        for index, (_, title, brief, criteria) in enumerate(normalized):
            code = await self._cards.next_card_code(project.id)
            saved_card = await self._cards.save(
                Card(
                    id=uuid4(),
                    project_id=project.id,
                    code=code,
                    title=title,
                    brief=brief,
                    acceptance_criteria=criteria,
                    column_id=self._state_machine.initial_column_id,
                    plan_id=plan.id,
                    created_at=base_time + timedelta(microseconds=index),
                )
            )
            created.append(saved_card)
            await self._audit_events.record(
                AuditEvent(
                    id=uuid4(),
                    card_id=saved_card.id,
                    actor="human",
                    event_type="card.created",
                    metadata={
                        "code": saved_card.code,
                        "column_id": saved_card.column_id,
                        "project_id": str(project.id),
                        "plan_id": str(plan.id),
                        "source": "ai_planner",
                    },
                )
            )

        plan.status = PlanStatus.APPROVED
        await self._plans.save(plan)
        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=None,
                actor="human",
                event_type="plan.approved",
                metadata={
                    "plan_id": str(plan.id),
                    "card_ids": [str(card.id) for card in created],
                    "card_codes": [card.code for card in created],
                    "count": len(created),
                },
            )
        )
        return created
