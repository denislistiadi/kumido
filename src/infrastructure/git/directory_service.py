"""Inspect and initialize local project folders under PROJECTS_ROOT."""

import asyncio
from pathlib import Path

from src.domain.errors import InvalidProjectDirectoryError
from src.domain.ports.project_directories import ProjectDirectoryInfo
from src.infrastructure.git.commands import execute_git, identity_args

_IGNORED_DIRECTORY_NAMES = frozenset({"node_modules"})


class ProjectDirectoryService:
    """List, inspect, and initialize folders directly under PROJECTS_ROOT."""

    def __init__(self, projects_root: Path) -> None:
        self._projects_root = projects_root

    async def list_directories(self) -> list[ProjectDirectoryInfo]:
        root = self._root()
        if not root.is_dir():
            return []
        results: list[ProjectDirectoryInfo] = []
        entries = sorted(root.iterdir(), key=lambda entry: entry.name.casefold())
        for entry in entries:
            if entry.name.startswith(".") or entry.name in _IGNORED_DIRECTORY_NAMES:
                continue
            if not await _is_directory(entry):
                continue
            resolved = entry.resolve()
            if resolved == root or not resolved.is_relative_to(root):
                continue
            if not await _is_directory(resolved):
                continue
            results.append(await self._inspect(resolved, name=entry.name, path=entry.name))
        return results

    async def inspect_directory(self, path: str) -> ProjectDirectoryInfo:
        root = self._root()
        resolved = self._resolve_target(root, path)
        return await self._inspect(
            resolved,
            name=resolved.name,
            path=self._relative(root, resolved),
        )

    async def init_git(self, path: str) -> ProjectDirectoryInfo:
        root = self._root()
        target = self._resolve_target(root, path)
        relative = self._relative(root, target)
        status = await self._inspect(target, name=target.name, path=relative)

        if not status.is_git_repo:
            initialized = await execute_git(target, "init", "-b", "main")
            if not initialized.ok:
                raise InvalidProjectDirectoryError(
                    f"Unable to initialize git repository in {relative!r}: "
                    f"{initialized.stderr.strip() or initialized.stdout.strip()}"
                )
            status = await self._inspect(target, name=target.name, path=relative)

        if not status.has_commits:
            await self._create_initial_commit(target, relative)
            status = await self._inspect(target, name=target.name, path=relative)
        return status

    def _root(self) -> Path:
        return self._projects_root.resolve()

    def _resolve_target(self, root: Path, path: str) -> Path:
        stripped = path.strip()
        if not stripped:
            raise InvalidProjectDirectoryError("Project directory path must not be blank")
        candidate = Path(stripped)
        resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
        if resolved == root or not resolved.is_relative_to(root):
            raise InvalidProjectDirectoryError(
                f"Project directory path escapes PROJECTS_ROOT: {path!r}"
            )
        if not resolved.is_dir():
            raise InvalidProjectDirectoryError(
                f"Project directory not found under PROJECTS_ROOT: {path!r}"
            )
        return resolved

    @staticmethod
    def _relative(root: Path, resolved: Path) -> str:
        return resolved.relative_to(root).as_posix()

    async def _create_initial_commit(self, target: Path, relative: str) -> None:
        added = await execute_git(target, "add", "-A")
        if not added.ok:
            raise InvalidProjectDirectoryError(
                f"Unable to stage files in {relative!r}: "
                f"{added.stderr.strip() or added.stdout.strip()}"
            )
        committed = await execute_git(
            target,
            *identity_args(),
            "commit",
            "--allow-empty",
            "-m",
            "Initial commit",
        )
        if not committed.ok:
            raise InvalidProjectDirectoryError(
                f"Unable to create initial commit in {relative!r}: "
                f"{committed.stderr.strip() or committed.stdout.strip()}"
            )

    async def _inspect(
        self,
        directory: Path,
        *,
        name: str,
        path: str,
    ) -> ProjectDirectoryInfo:
        if not await _is_git_repository(directory):
            return ProjectDirectoryInfo(
                name=name,
                path=path,
                is_git_repo=False,
                default_branch=None,
                has_commits=False,
                is_dirty=False,
            )

        default_branch = await _detect_default_branch(directory)
        has_commits = await _has_commits(directory)
        is_dirty = await _is_dirty(directory)
        return ProjectDirectoryInfo(
            name=name,
            path=path,
            is_git_repo=True,
            default_branch=default_branch,
            has_commits=has_commits,
            is_dirty=is_dirty,
        )


async def _is_directory(path: Path) -> bool:
    return await asyncio.to_thread(path.is_dir)


async def _is_git_repository(directory: Path) -> bool:
    if not await _path_exists(directory / ".git"):
        return False
    result = await execute_git(directory, "rev-parse", "--is-inside-work-tree")
    return result.ok and result.stdout.strip() == "true"


async def _path_exists(path: Path) -> bool:
    return await asyncio.to_thread(path.exists)


async def _detect_default_branch(directory: Path) -> str | None:
    current = await execute_git(directory, "symbolic-ref", "--quiet", "--short", "HEAD")
    if current.ok and current.stdout.strip():
        return current.stdout.strip()
    for candidate in ("main", "master"):
        exists = await execute_git(
            directory,
            "rev-parse",
            "--verify",
            "--quiet",
            f"refs/heads/{candidate}",
        )
        if exists.ok:
            return candidate
    return None


async def _has_commits(directory: Path) -> bool:
    result = await execute_git(directory, "rev-parse", "--verify", "--quiet", "HEAD")
    return result.ok and bool(result.stdout.strip())


async def _is_dirty(directory: Path) -> bool:
    result = await execute_git(directory, "status", "--porcelain")
    return result.ok and bool(result.stdout.strip())
