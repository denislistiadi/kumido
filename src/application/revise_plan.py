"""Request a contextual planner revision or retry a failed plan."""

from uuid import UUID, uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.plan import Plan, PlanStatus
from src.domain.errors import InvalidInputError, PlanNotFoundError, PlanStateError
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import AuditEventRepository, PlanRepository


class RevisePlanUseCase:
    """Reset a reviewable or failed plan to DRAFTING and enqueue the planner."""

    def __init__(
        self,
        plans: PlanRepository,
        audit_events: AuditEventRepository,
        queue: JobQueue,
    ) -> None:
        self._plans = plans
        self._audit_events = audit_events
        self._queue = queue

    async def execute(
        self,
        plan_id: UUID,
        feedback: str | None = None,
        *,
        enqueue: bool = True,
    ) -> Plan:
        plan = await self._plans.get_for_update(plan_id)
        if plan is None:
            raise PlanNotFoundError(plan_id)
        normalized_feedback = (feedback or "").strip()
        if plan.status is PlanStatus.READY_FOR_REVIEW:
            if not normalized_feedback:
                raise InvalidInputError("Revision feedback must not be blank")
        elif plan.status is not PlanStatus.FAILED:
            raise PlanStateError(plan.id, plan.status.value, "be revised")

        plan.status = PlanStatus.DRAFTING
        plan.revision_count += 1
        if normalized_feedback:
            plan.feedback_history.append(normalized_feedback)
        plan.error_message = None
        plan.log_text = ""
        saved = await self._plans.save(plan)
        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=None,
                actor="human",
                event_type="plan.revised",
                metadata={
                    "plan_id": str(saved.id),
                    "revision_count": saved.revision_count,
                    "retry": not normalized_feedback,
                },
            )
        )
        if enqueue:
            await self._queue.enqueue_planner_run(saved.id)
        return saved
