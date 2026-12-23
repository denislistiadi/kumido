"""Persist manual edits to a plan's draft cards for human review."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.plan import Plan, PlanDraftCard, PlanStatus
from src.domain.errors import InvalidInputError, PlanNotFoundError, PlanStateError
from src.domain.ports.repositories import AuditEventRepository, PlanRepository


class UpdatePlanDraftUseCase:
    """Replace the editable draft card list while a plan awaits review."""

    def __init__(
        self,
        plans: PlanRepository,
        audit_events: AuditEventRepository,
    ) -> None:
        self._plans = plans
        self._audit_events = audit_events

    async def execute(
        self,
        plan_id: UUID,
        draft_cards: Sequence[PlanDraftCard],
    ) -> Plan:
        plan = await self._plans.get_for_update(plan_id)
        if plan is None:
            raise PlanNotFoundError(plan_id)
        if plan.status is not PlanStatus.READY_FOR_REVIEW:
            raise PlanStateError(plan.id, plan.status.value, "be edited")

        seen_ids: set[UUID] = set()
        normalized: list[PlanDraftCard] = []
        for index, card in enumerate(draft_cards, start=1):
            title = card.title.strip()
            brief = card.brief.strip()
            if not title:
                raise InvalidInputError("Draft card title must not be blank")
            if not brief:
                raise InvalidInputError("Draft card brief must not be blank")
            if card.id in seen_ids:
                raise InvalidInputError(f"Duplicate draft card id: {card.id}")
            seen_ids.add(card.id)
            normalized.append(
                PlanDraftCard(
                    id=card.id,
                    title=title,
                    brief=brief,
                    acceptance_criteria=[
                        item.strip() for item in card.acceptance_criteria if item.strip()
                    ],
                    target_files=[item.strip() for item in card.target_files if item.strip()],
                    selected=card.selected,
                    order=index,
                )
            )
        plan.draft_cards = normalized
        saved = await self._plans.save(plan)
        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=None,
                actor="human",
                event_type="plan.updated",
                metadata={
                    "plan_id": str(saved.id),
                    "draft_count": len(saved.draft_cards),
                    "selected_count": sum(1 for card in saved.draft_cards if card.selected),
                },
            )
        )
        return saved
