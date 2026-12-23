"""FastAPI lifespan resources and dependency wiring for the API process."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Annotated, cast

from arq.connections import ArqRedis, create_pool
from fastapi import Depends, FastAPI, Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.application import (
    CancelRunUseCase,
    CreateProjectUseCase,
    InitProjectGitUseCase,
    ListProjectDirectoriesUseCase,
)
from src.config import Settings, get_settings
from src.domain.agents import AgentRegistry
from src.domain.ports.project_directories import ProjectDirectoryGateway
from src.domain.ports.queue import JobQueue
from src.domain.ports.repositories import (
    AgentRunRepository,
    AuditEventRepository,
    CardRepository,
    HandoffReportRepository,
    PlanRepository,
    ProjectRepository,
)
from src.domain.state_machine import WorkflowStateMachine
from src.domain.workflow import WorkflowDefinition
from src.infrastructure.config_loader import YAMLConfigLoader
from src.infrastructure.db.repositories import (
    SqlAgentRunRepository,
    SqlAuditEventRepository,
    SqlCardRepository,
    SqlHandoffReportRepository,
    SqlPlanRepository,
    SqlProjectRepository,
)
from src.infrastructure.db.session import build_engine, build_session_factory
from src.infrastructure.git.directory_service import ProjectDirectoryService
from src.infrastructure.git.worktree_manager import GitWorktreeManager
from src.infrastructure.queue.arq_queue import ArqJobQueue, redis_settings_from_url


@dataclass(slots=True)
class ApiState:
    """Process-wide resources shared by API requests and SSE streams."""

    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker[AsyncSession]
    redis: ArqRedis
    queue: ArqJobQueue
    config_loader: YAMLConfigLoader
    agent_registry: AgentRegistry
    directories: ProjectDirectoryGateway
    worktree_manager: GitWorktreeManager
    _workflows: dict[str, WorkflowDefinition] = field(
        default_factory=dict,
        init=False,
        repr=False,
    )
    _state_machines: dict[str, WorkflowStateMachine] = field(
        default_factory=dict,
        init=False,
        repr=False,
    )

    def workflow_for(self, workflow_name: str) -> WorkflowDefinition:
        """Load and cache the workflow definition for a project workflow name."""
        workflow = self._workflows.get(workflow_name)
        if workflow is None:
            workflow = self.config_loader.load_workflow(
                workflow_name,
                agents=self.agent_registry,
            )
            self._workflows[workflow_name] = workflow
        return workflow

    def state_machine_for(self, workflow_name: str) -> WorkflowStateMachine:
        """Return the cached state machine for a workflow name."""
        machine = self._state_machines.get(workflow_name)
        if machine is None:
            machine = WorkflowStateMachine(self.workflow_for(workflow_name))
            self._state_machines[workflow_name] = machine
        return machine


def _resolve_settings(app: FastAPI) -> Settings:
    override = app.dependency_overrides.get(get_settings)
    if override is not None:
        return cast(Settings, override())
    return get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create and dispose database, Redis, and configuration resources."""
    settings = _resolve_settings(app)
    loader = YAMLConfigLoader(settings.configs_dir)
    registry = loader.load_agent_registry()
    engine = build_engine(settings.database_url)
    try:
        redis = await create_pool(redis_settings_from_url(settings.redis_url))
        try:
            app.state.api = ApiState(
                settings=settings,
                engine=engine,
                session_factory=build_session_factory(engine),
                redis=redis,
                queue=ArqJobQueue(redis),
                config_loader=loader,
                agent_registry=registry,
                directories=ProjectDirectoryService(settings.projects_root),
                worktree_manager=GitWorktreeManager(
                    settings.workspaces_root,
                    settings.projects_root,
                ),
            )
            yield
        finally:
            await redis.aclose()
    finally:
        await engine.dispose()


def get_api_state(request: Request) -> ApiState:
    """Return the initialized API state attached during lifespan startup."""
    state = getattr(request.app.state, "api", None)
    if not isinstance(state, ApiState):
        raise RuntimeError("API resources have not been initialized")
    return state


async def get_session(
    state: Annotated[ApiState, Depends(get_api_state)],
) -> AsyncIterator[AsyncSession]:
    """Yield one database session per request and roll back on failure."""
    async with state.session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def get_project_repository(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProjectRepository:
    return SqlProjectRepository(session)


def get_card_repository(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> CardRepository:
    return SqlCardRepository(session)


def get_plan_repository(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PlanRepository:
    return SqlPlanRepository(session)


def get_agent_run_repository(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AgentRunRepository:
    return SqlAgentRunRepository(session)


def get_handoff_report_repository(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> HandoffReportRepository:
    return SqlHandoffReportRepository(session)


def get_audit_event_repository(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> AuditEventRepository:
    return SqlAuditEventRepository(session)


def get_job_queue(state: Annotated[ApiState, Depends(get_api_state)]) -> JobQueue:
    return state.queue


def get_project_directories(
    state: Annotated[ApiState, Depends(get_api_state)],
) -> ProjectDirectoryGateway:
    return state.directories


def get_worktree_manager(
    state: Annotated[ApiState, Depends(get_api_state)],
) -> GitWorktreeManager:
    return state.worktree_manager


def get_create_project_use_case(
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    directories: Annotated[ProjectDirectoryGateway, Depends(get_project_directories)],
) -> CreateProjectUseCase:
    return CreateProjectUseCase(projects, audit_events, directories)


def get_list_project_directories_use_case(
    directories: Annotated[ProjectDirectoryGateway, Depends(get_project_directories)],
) -> ListProjectDirectoriesUseCase:
    return ListProjectDirectoriesUseCase(directories)


def get_init_project_git_use_case(
    directories: Annotated[ProjectDirectoryGateway, Depends(get_project_directories)],
) -> InitProjectGitUseCase:
    return InitProjectGitUseCase(directories)


def get_cancel_run_use_case(
    runs: Annotated[AgentRunRepository, Depends(get_agent_run_repository)],
    audit_events: Annotated[AuditEventRepository, Depends(get_audit_event_repository)],
    queue: Annotated[JobQueue, Depends(get_job_queue)],
) -> CancelRunUseCase:
    return CancelRunUseCase(runs, audit_events, queue)
