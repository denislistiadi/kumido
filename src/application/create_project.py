"""Create a project and record its audit event."""

from uuid import uuid4

from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.project import Project
from src.domain.errors import InvalidInputError
from src.domain.ports.repositories import AuditEventRepository, ProjectRepository


class CreateProjectUseCase:
    """Register a new project with its card allocation settings."""

    def __init__(
        self,
        projects: ProjectRepository,
        audit_events: AuditEventRepository,
    ) -> None:
        self._projects = projects
        self._audit_events = audit_events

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
