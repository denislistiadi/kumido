"""Discovery and initialization contract for local project directories."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class ProjectDirectoryInfo:
    """Inspectable state of one subdirectory under PROJECTS_ROOT."""

    name: str
    path: str
    is_git_repo: bool
    default_branch: str | None
    has_commits: bool
    is_dirty: bool


class ProjectDirectoryGateway(Protocol):
    """List, inspect, and initialize local folders under PROJECTS_ROOT."""

    async def list_directories(self) -> list[ProjectDirectoryInfo]: ...

    async def inspect_directory(self, path: str) -> ProjectDirectoryInfo: ...

    async def init_git(self, path: str) -> ProjectDirectoryInfo: ...
