"""Discard a plan that should no longer be reviewed or approved."""

from uuid import UUID, uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.plan import Plan, PlanStatus
from src.domain.errors import PlanNotFoundError, PlanStateError
from src.domain.ports.repositories import AuditEventRepository, PlanRepository


class DiscardPlanUseCase:
    """Mark a reviewable or failed plan as DISCARDED."""

    def __init__(
        self,
        plans: PlanRepository,
        audit_events: AuditEventRepository,
    ) -> None:
        self._plans = plans
        self._audit_events = audit_events

    async def execute(self, plan_id: UUID) -> Plan:
        plan = await self._plans.get_for_update(plan_id)
        if plan is None:
            raise PlanNotFoundError(plan_id)
        if plan.status in (PlanStatus.APPROVED, PlanStatus.DRAFTING):
            raise PlanStateError(plan.id, plan.status.value, "be discarded")
        if plan.status is PlanStatus.DISCARDED:
            return plan

        plan.status = PlanStatus.DISCARDED
        saved = await self._plans.save(plan)
        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=None,
                actor="human",
                event_type="plan.discarded",
                metadata={"plan_id": str(saved.id)},
            )
        )
        return saved
