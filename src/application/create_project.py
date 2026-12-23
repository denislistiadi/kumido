"""Create a project and record its audit event."""

from uuid import uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.project import Project
from src.domain.errors import InvalidInputError
from src.domain.git_source import is_remote_git_url
from src.domain.ports.project_directories import ProjectDirectoryGateway
from src.domain.ports.repositories import AuditEventRepository, ProjectRepository


class CreateProjectUseCase:
    """Register a new project with its card allocation settings."""

    def __init__(
        self,
        projects: ProjectRepository,
        audit_events: AuditEventRepository,
        directories: ProjectDirectoryGateway | None = None,
    ) -> None:
        self._projects = projects
        self._audit_events = audit_events
        self._directories = directories

    async def execute(
        self,
        name: str,
        slug: str,
        repo_url: str,
        *,
        card_prefix: str = "KMD",
        default_branch: str = "main",
        workflow_name: str = "engineering",
    ) -> Project:
        normalized = {
            "name": name.strip(),
            "slug": slug.strip(),
            "repo_url": repo_url.strip(),
            "card_prefix": card_prefix.strip().upper(),
            "default_branch": default_branch.strip(),
            "workflow_name": workflow_name.strip(),
        }
        blank = [field for field, value in normalized.items() if not value]
        if blank:
            raise InvalidInputError(f"Project fields must not be blank: {', '.join(blank)}")

        source = normalized["repo_url"]
        if self._directories is not None and not is_remote_git_url(source):
            directory = await self._directories.inspect_directory(source)
            if not directory.is_git_repo:
                raise InvalidInputError(
                    f"Local project directory {directory.path!r} is not a Git repository. "
                    "Initialize Git first."
                )
            if not directory.has_commits:
                raise InvalidInputError(
                    f"Local project directory {directory.path!r} has no commits. "
                    "Create an initial commit first."
                )
            normalized["repo_url"] = directory.path

        project = Project(
            id=uuid4(),
            name=normalized["name"],
            slug=normalized["slug"],
            repo_url=normalized["repo_url"],
            card_prefix=normalized["card_prefix"],
            default_branch=normalized["default_branch"],
            workflow_name=normalized["workflow_name"],
        )
        saved = await self._projects.save(project)
        await self._audit_events.record(
            AuditEvent(
                id=uuid4(),
                card_id=None,
                actor="human",
                event_type="project.created",
                metadata={
                    "project_id": str(saved.id),
                    "slug": saved.slug,
                    "name": saved.name,
                },
            )
        )
        return saved
