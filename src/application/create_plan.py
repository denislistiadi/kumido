"""Create an AI planner plan and schedule its inspection run."""

from uuid import UUID, uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.plan import Plan, PlanStatus
from src.domain.errors import InvalidInputError, ProjectNotFoundError
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import (
    AuditEventRepository,
    PlanRepository,
    ProjectRepository,
)


class CreatePlanUseCase:
    """Store a new DRAFTING plan and enqueue the planner worker job."""

    def __init__(
        self,
        projects: ProjectRepository,
        plans: PlanRepository,
        audit_events: AuditEventRepository,
        queue: JobQueue,
    ) -> None:
        self._projects = projects
        self._plans = plans
        self._audit_events = audit_events
        self._queue = queue

    async def execute(
        self,
        project_id: UUID,
        prompt: str,
        *,
        enqueue: bool = True,
    ) -> Plan:
        normalized_prompt = prompt.strip()
        if not normalized_prompt:
            raise InvalidInputError("Plan prompt must not be blank")
        project = await self._projects.get_by_id(project_id)
        if project is None:
            raise ProjectNotFoundError(project_id)

        saved = await self._plans.save(
            Plan(
                id=uuid4(),
                project_id=project.id,
                prompt=normalized_prompt,
                status=PlanStatus.DRAFTING,
            )
        )
        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=None,
                actor="human",
                event_type="plan.created",
                metadata={
                    "plan_id": str(saved.id),
                    "project_id": str(project.id),
                    "status": saved.status.value,
                },
            )
        )
        if enqueue:
            await self._queue.enqueue_planner_run(saved.id)
        return saved
