"""Project REST endpoints backed by repository reads and application use cases."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.application import (
    CreateProjectUseCase,
    InitProjectGitUseCase,
    ListProjectDirectoriesUseCase,
)
from src.domain.errors import ProjectNotFoundError
from src.domain.ports.repositories import ProjectRepository
from src.interfaces.api.auth import require_admin
from src.interfaces.api.deps import (
    ApiState,
    get_api_state,
    get_create_project_use_case,
    get_init_project_git_use_case,
    get_list_project_directories_use_case,
    get_project_repository,
    get_session,
)
from src.interfaces.api.schemas import (
    CreateProjectRequest,
    InitProjectGitRequest,
    ProjectDirectoryResponse,
    ProjectResponse,
    WorkflowResponse,
    project_directory_response,
    project_response,
    workflow_response,
)

router = APIRouter(
    prefix="/api/projects",
    tags=["projects"],
    dependencies=[Depends(require_admin)],
)


@router.get("/directories", response_model=list[ProjectDirectoryResponse])
async def list_project_directories(
    use_case: Annotated[
        ListProjectDirectoriesUseCase,
        Depends(get_list_project_directories_use_case),
    ],
) -> list[ProjectDirectoryResponse]:
    """List local folders available under PROJECTS_ROOT for the folder picker."""
    directories = await use_case.execute()
    return [project_directory_response(directory) for directory in directories]


@router.post(
    "/directories/init-git",
    response_model=ProjectDirectoryResponse,
)
async def init_project_git(
    payload: InitProjectGitRequest,
    use_case: Annotated[
        InitProjectGitUseCase,
        Depends(get_init_project_git_use_case),
    ],
) -> ProjectDirectoryResponse:
    """Initialize Git and an initial commit in a folder under PROJECTS_ROOT."""
    directory = await use_case.execute(payload.path)
    return project_directory_response(directory)


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
async def create_project(
    payload: CreateProjectRequest,
    use_case: Annotated[CreateProjectUseCase, Depends(get_create_project_use_case)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ProjectResponse:
    """Register a project and allocate its card code sequence."""
    project = await use_case.execute(
        payload.name,
        payload.slug,
        payload.repo_url,
        card_prefix=payload.card_prefix,
        default_branch=payload.default_branch,
        workflow_name=payload.workflow_name,
    )
    await session.commit()
    return project_response(project)


@router.get("", response_model=list[ProjectResponse])
async def list_projects(
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> list[ProjectResponse]:
    """List every registered project."""
    return [project_response(project) for project in await projects.list_all()]


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
) -> ProjectResponse:
    """Return one project by id."""
    project = await projects.get_by_id(project_id)
    if project is None:
        raise ProjectNotFoundError(project_id)
    return project_response(project)


@router.get("/{project_id}/workflow", response_model=WorkflowResponse)
async def get_project_workflow(
    project_id: UUID,
    projects: Annotated[ProjectRepository, Depends(get_project_repository)],
    state: Annotated[ApiState, Depends(get_api_state)],
) -> WorkflowResponse:
    """Return the configured columns and transitions for a project's workflow."""
    project = await projects.get_by_id(project_id)
    if project is None:
        raise ProjectNotFoundError(project_id)
    return workflow_response(state.workflow_for(project.workflow_name))
