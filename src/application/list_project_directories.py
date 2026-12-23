"""List local project directories available under PROJECTS_ROOT."""

from src.domain.ports.project_directories import (
    ProjectDirectoryGateway,
    ProjectDirectoryInfo,
)


class ListProjectDirectoriesUseCase:
    """Return inspectable subdirectories for the folder picker."""

    def __init__(self, directories: ProjectDirectoryGateway) -> None:
        self._directories = directories

    async def execute(self) -> list[ProjectDirectoryInfo]:
        return await self._directories.list_directories()
