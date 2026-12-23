"""PostgreSQL repository implementations for the domain repository ports."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card, format_card_code
from src.domain.entities.handoff_report import HandoffReport
from src.domain.entities.plan import Plan
from src.domain.entities.project import Project
from src.domain.errors import ProjectNotFoundError
from src.infrastructure.db.mappers import (
    agent_run_to_domain,
    apply_agent_run,
    apply_audit_event,
    apply_card,
    apply_handoff_report,
    apply_plan,
    apply_project,
    audit_event_to_domain,
    card_to_domain,
    handoff_report_to_domain,
    plan_to_domain,
    project_to_domain,
)
from src.infrastructure.db.models import (
    AgentRunModel,
    AuditEventModel,
    CardModel,
    HandoffReportModel,
    PlanModel,
    ProjectModel,
)


class SqlProjectRepository:
    """PostgreSQL implementation of `ProjectRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, project_id: UUID) -> Project | None:
        model = await self._session.get(ProjectModel, project_id)
        return None if model is None else project_to_domain(model)

    async def get_by_slug(self, slug: str) -> Project | None:
        model = await self._session.scalar(select(ProjectModel).where(ProjectModel.slug == slug))
        return None if model is None else project_to_domain(model)

    async def save(self, project: Project) -> Project:
        model = await self._session.get(ProjectModel, project.id)
        if model is None:
            model = ProjectModel(id=project.id)
            self._session.add(model)
        apply_project(project, model)
        await self._session.flush()
        await self._session.refresh(model)
        return project_to_domain(model)

    async def list_all(self) -> list[Project]:
        models = await self._session.scalars(
            select(ProjectModel).order_by(ProjectModel.created_at.asc(), ProjectModel.id.asc())
        )
        return [project_to_domain(model) for model in models.all()]


class SqlCardRepository:
    """PostgreSQL implementation of `CardRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, card_id: UUID) -> Card | None:
        model = await self._session.get(CardModel, card_id)
        return None if model is None else card_to_domain(model)

    async def next_card_code(self, project_id: UUID) -> str:
        """Allocate the next card code inside the caller's transaction.

        The project row is locked with `SELECT ... FOR UPDATE` until the
        transaction ends, so concurrent allocations for the same project
        serialize and never produce duplicate codes.
        """
        project = await self._session.scalar(
            select(ProjectModel)
            .where(ProjectModel.id == project_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if project is None:
            raise ProjectNotFoundError(project_id)
        code = format_card_code(project.card_prefix, project.next_card_seq)
        project.next_card_seq += 1
        await self._session.flush()
        return code

    async def save(self, card: Card) -> Card:
        model = await self._session.get(CardModel, card.id)
        if model is None:
            model = CardModel(id=card.id)
            self._session.add(model)
        apply_card(card, model)
        await self._session.flush()
        await self._session.refresh(model)
        return card_to_domain(model)

    async def list_by_project(self, project_id: UUID) -> list[Card]:
        models = await self._session.scalars(
            select(CardModel)
            .where(CardModel.project_id == project_id)
            .order_by(CardModel.created_at.asc(), CardModel.id.asc())
        )
        return [card_to_domain(model) for model in models.all()]


class SqlPlanRepository:
    """PostgreSQL implementation of `PlanRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, plan_id: UUID) -> Plan | None:
        model = await self._session.get(PlanModel, plan_id)
        return None if model is None else plan_to_domain(model)

    async def get_for_update(self, plan_id: UUID) -> Plan | None:
        model = await self._session.scalar(
            select(PlanModel)
            .where(PlanModel.id == plan_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return None if model is None else plan_to_domain(model)

    async def save(self, plan: Plan) -> Plan:
        model = await self._session.get(PlanModel, plan.id)
        if model is None:
            model = PlanModel(id=plan.id)
            self._session.add(model)
        apply_plan(plan, model)
        await self._session.flush()
        await self._session.refresh(model)
        return plan_to_domain(model)

    async def list_by_project(self, project_id: UUID) -> list[Plan]:
        models = await self._session.scalars(
            select(PlanModel)
            .where(PlanModel.project_id == project_id)
            .order_by(PlanModel.created_at.desc(), PlanModel.id.desc())
        )
        return [plan_to_domain(model) for model in models.all()]


class SqlAgentRunRepository:
    """PostgreSQL implementation of `AgentRunRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, run_id: UUID) -> AgentRun | None:
        model = await self._session.get(AgentRunModel, run_id)
        return None if model is None else agent_run_to_domain(model)

    async def save(self, run: AgentRun) -> AgentRun:
        model = await self._session.get(AgentRunModel, run.id)
        if model is None:
            model = AgentRunModel(id=run.id)
            self._session.add(model)
        apply_agent_run(run, model)
        await self._session.flush()
        await self._session.refresh(model)
        return agent_run_to_domain(model)

    async def list_by_card(self, card_id: UUID) -> list[AgentRun]:
        models = await self._session.scalars(
            select(AgentRunModel)
            .where(AgentRunModel.card_id == card_id)
            .order_by(AgentRunModel.created_at.asc(), AgentRunModel.id.asc())
        )
        return [agent_run_to_domain(model) for model in models.all()]

    async def list_by_status(self, status: AgentRunStatus) -> list[AgentRun]:
        models = await self._session.scalars(
            select(AgentRunModel)
            .where(AgentRunModel.status == status.value)
            .order_by(AgentRunModel.created_at.asc(), AgentRunModel.id.asc())
        )
        return [agent_run_to_domain(model) for model in models.all()]


class SqlHandoffReportRepository:
    """PostgreSQL implementation of `HandoffReportRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_run_id(self, run_id: UUID) -> HandoffReport | None:
        model = await self._session.scalar(
            select(HandoffReportModel).where(HandoffReportModel.run_id == run_id)
        )
        return None if model is None else handoff_report_to_domain(model)

    async def save(self, report: HandoffReport) -> HandoffReport:
        model = await self._session.get(HandoffReportModel, report.id)
        if model is None:
            model = HandoffReportModel(id=report.id)
            self._session.add(model)
        apply_handoff_report(report, model)
        await self._session.flush()
        await self._session.refresh(model)
        return handoff_report_to_domain(model)

    async def list_by_card(self, card_id: UUID) -> list[HandoffReport]:
        models = await self._session.scalars(
            select(HandoffReportModel)
            .where(HandoffReportModel.card_id == card_id)
            .order_by(HandoffReportModel.created_at.desc(), HandoffReportModel.id.desc())
        )
        return [handoff_report_to_domain(model) for model in models.all()]


class SqlAuditEventRepository:
    """PostgreSQL implementation of `AuditEventRepository`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record(self, event: AuditEvent) -> AuditEvent:
        model = AuditEventModel(id=event.id)
        apply_audit_event(event, model)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return audit_event_to_domain(model)

    async def list_by_card(self, card_id: UUID) -> list[AuditEvent]:
        models = await self._session.scalars(
            select(AuditEventModel)
            .where(AuditEventModel.card_id == card_id)
            .order_by(AuditEventModel.created_at.desc(), AuditEventModel.id.desc())
        )
        return [audit_event_to_domain(model) for model in models.all()]
