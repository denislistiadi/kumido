"""Initialize a local project folder as a Git repository with an initial commit."""

from src.domain.ports.project_directories import (
    ProjectDirectoryGateway,
    ProjectDirectoryInfo,
)


class InitProjectGitUseCase:
    """Prepare a folder under PROJECTS_ROOT for use with Git worktrees."""

    def __init__(self, directories: ProjectDirectoryGateway) -> None:
        self._directories = directories

    async def execute(self, path: str) -> ProjectDirectoryInfo:
        return await self._directories.init_git(path)
