"""Repository contracts for domain entities."""

from typing import Protocol
from uuid import UUID

from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.entities.handoff_report import HandoffReport
from src.domain.entities.plan import Plan
from src.domain.entities.project import Project


class ProjectRepository(Protocol):
    """Persistence contract for projects."""

    async def get_by_id(self, project_id: UUID) -> Project | None: ...

    async def get_by_slug(self, slug: str) -> Project | None: ...

    async def save(self, project: Project) -> Project: ...

    async def list_all(self) -> list[Project]: ...


class CardRepository(Protocol):
    """Persistence contract for cards."""

    async def get_by_id(self, card_id: UUID) -> Card | None: ...

    async def next_card_code(self, project_id: UUID) -> str: ...

    async def save(self, card: Card) -> Card: ...

    async def list_by_project(self, project_id: UUID) -> list[Card]: ...


class PlanRepository(Protocol):
    """Persistence contract for AI planner plans."""

    async def get_by_id(self, plan_id: UUID) -> Plan | None: ...

    async def get_for_update(self, plan_id: UUID) -> Plan | None: ...

    async def save(self, plan: Plan) -> Plan: ...

    async def list_by_project(self, project_id: UUID) -> list[Plan]: ...


class AgentRunRepository(Protocol):
    """Persistence contract for agent runs."""

    async def get_by_id(self, run_id: UUID) -> AgentRun | None: ...

    async def save(self, run: AgentRun) -> AgentRun: ...

    async def list_by_card(self, card_id: UUID) -> list[AgentRun]: ...

    async def list_by_status(self, status: AgentRunStatus) -> list[AgentRun]: ...


class HandoffReportRepository(Protocol):
    """Persistence contract for handoff reports."""

    async def get_by_run_id(self, run_id: UUID) -> HandoffReport | None: ...

    async def save(self, report: HandoffReport) -> HandoffReport: ...

    async def list_by_card(self, card_id: UUID) -> list[HandoffReport]: ...


class AuditEventRepository(Protocol):
    """Persistence contract for audit events."""

    async def record(self, event: AuditEvent) -> AuditEvent: ...

    async def list_by_card(self, card_id: UUID) -> list[AuditEvent]: ...
