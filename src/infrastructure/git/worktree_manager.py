"""Manage isolated git worktrees for local and mirrored project repositories."""

import asyncio
import re
import shutil
from pathlib import Path

from src.domain.errors import (
    BranchApprovalError,
    InvalidProjectDirectoryError,
    WorkingTreeDirtyError,
    WorktreeError,
)
from src.domain.git_source import is_remote_git_url
from src.domain.ports.worktree import WorktreeInfo
from src.infrastructure.git.commands import execute_git, identity_args

_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_BRANCH_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")
_EXCLUDE_ENTRY = ".kumido/"


def _validate_name(label: str, value: str) -> None:
    if not _SAFE_NAME.fullmatch(value):
        raise WorktreeError(f"Invalid {label}: {value!r}")


def _validate_branch_name(label: str, value: str) -> None:
    if (
        not _BRANCH_NAME.fullmatch(value)
        or ".." in value
        or "//" in value
        or value.endswith("/")
    ):
        raise WorktreeError(f"Invalid {label}: {value!r}")


class GitWorktreeManager:
    """Provision one isolated worktree per card inside the workspaces volume."""

    def __init__(self, workspaces_root: Path, projects_root: Path | None = None) -> None:
        self._workspaces_root = workspaces_root
        self._projects_root = projects_root if projects_root is not None else Path("/projects")
        self._locks: dict[str, asyncio.Lock] = {}
        self._local_repos: dict[str, Path] = {}

    async def ensure_repo(
        self,
        slug: str,
        repo_url: str,
        *,
        default_branch: str = "main",
    ) -> Path:
        """Resolve a local project repository or clone/fetch the legacy mirror."""
        _validate_name("project slug", slug)
        _validate_branch_name("default branch", default_branch)
        if not repo_url.strip():
            raise WorktreeError("Repository URL must not be blank")

        resolved_path, is_local = self._resolve_source(slug, repo_url)
        async with self._lock_for(slug):
            if is_local:
                return await self._ensure_local_repo(slug, resolved_path, default_branch)
            return await self._ensure_mirror_repo(slug, repo_url, default_branch)

    async def _ensure_local_repo(
        self,
        slug: str,
        repo_path: Path,
        default_branch: str,
    ) -> Path:
        if not await asyncio.to_thread(repo_path.is_dir):
            raise WorktreeError(f"Local project repository not found: {repo_path}")
        if not await self._is_git_worktree_root(repo_path):
            raise WorktreeError(f"Directory is not a git repository: {repo_path}")
        if not await self._ref_exists(repo_path, f"refs/heads/{default_branch}"):
            raise WorktreeError(
                f"Default branch {default_branch!r} not found in {repo_path}"
            )
        self._ensure_exclude(repo_path)
        self._remember_local_repo(slug, repo_path)
        return repo_path

    async def _ensure_mirror_repo(
        self,
        slug: str,
        repo_url: str,
        default_branch: str,
    ) -> Path:
        repo_path = self._repo_path(slug)
        if repo_path.is_dir():
            # Avoid --prune: in a mirror clone it deletes local card branches
            # (kumido/<code>) that are not present on the upstream remote.
            await self._run_git(repo_path, "fetch", "origin")
        else:
            repo_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                await self._run_git(
                    None,
                    "clone",
                    "--mirror",
                    repo_url,
                    str(repo_path),
                )
            except WorktreeError:
                if repo_path.exists():
                    shutil.rmtree(repo_path, ignore_errors=True)
                raise
        self._clear_local_repo(slug)
        self._ensure_exclude(repo_path)
        if not await self._ref_exists(repo_path, f"refs/heads/{default_branch}"):
            raise WorktreeError(
                f"Default branch {default_branch!r} not found in {repo_path}"
            )
        return repo_path

    async def create_worktree(
        self,
        slug: str,
        card_code: str,
        *,
        base_branch: str = "main",
    ) -> WorktreeInfo:
        """Create or reuse the card branch and its isolated worktree."""
        _validate_name("project slug", slug)
        _validate_name("card code", card_code)
        _validate_branch_name("base branch", base_branch)

        repo_path = self._known_repo_path(slug)
        branch_name = self._branch_name(card_code)
        worktree_path = self._worktree_path(slug, card_code)
        async with self._lock_for(slug):
            if not repo_path.is_dir():
                raise WorktreeError(f"Repository is not initialized: {repo_path}")
            self._ensure_exclude(repo_path)
            branch_exists = await self._ref_exists(repo_path, f"refs/heads/{branch_name}")
            if worktree_path.exists():
                if not branch_exists:
                    raise WorktreeError(
                        f"Worktree path exists without branch {branch_name}: {worktree_path}"
                    )
                return WorktreeInfo(repo_path, worktree_path, branch_name)

            worktree_path.parent.mkdir(parents=True, exist_ok=True)
            if branch_exists:
                await self._run_git(
                    repo_path,
                    "worktree",
                    "add",
                    str(worktree_path),
                    branch_name,
                )
            else:
                if not await self._ref_exists(repo_path, f"refs/heads/{base_branch}"):
                    raise WorktreeError(
                        f"Base branch {base_branch!r} not found in {repo_path}"
                    )
                await self._run_git(
                    repo_path,
                    "worktree",
                    "add",
                    "-b",
                    branch_name,
                    str(worktree_path),
                    base_branch,
                )
        return WorktreeInfo(repo_path, worktree_path, branch_name)

    async def create_inspection_worktree(
        self,
        slug: str,
        worktree_key: str,
        *,
        source: str,
        default_branch: str = "main",
    ) -> Path:
        """Create a detached read-only inspection worktree without a local branch."""
        _validate_name("project slug", slug)
        _validate_name("worktree key", worktree_key)
        _validate_branch_name("default branch", default_branch)
        repo_path = self._resolve_repo_path(slug, source)
        worktree_path = self._workspaces_root / slug / "worktrees" / worktree_key
        async with self._lock_for(slug):
            if not await asyncio.to_thread(repo_path.is_dir):
                raise WorktreeError(f"Repository is not initialized: {repo_path}")
            if not await self._ref_exists(
                repo_path, f"refs/heads/{default_branch}"
            ):
                raise WorktreeError(
                    f"Default branch {default_branch!r} not found in {repo_path}"
                )
            self._ensure_exclude(repo_path)
            if await asyncio.to_thread(worktree_path.exists):
                await self._remove_inspection_path(repo_path, worktree_path)
            await asyncio.to_thread(worktree_path.parent.mkdir, parents=True, exist_ok=True)
            result = await execute_git(
                repo_path,
                "worktree",
                "add",
                "--detach",
                str(worktree_path),
                default_branch,
            )
            if not result.ok:
                raise WorktreeError(result.failure_message())
        return worktree_path

    async def remove_inspection_worktree(
        self,
        slug: str,
        worktree_key: str,
        *,
        source: str,
    ) -> None:
        """Remove a detached inspection worktree and leave all branches untouched."""
        _validate_name("project slug", slug)
        _validate_name("worktree key", worktree_key)
        repo_path = self._resolve_repo_path(slug, source)
        worktree_path = self._workspaces_root / slug / "worktrees" / worktree_key
        async with self._lock_for(slug):
            if await asyncio.to_thread(worktree_path.exists):
                should_prune = await asyncio.to_thread(repo_path.is_dir)
                if should_prune:
                    await self._remove_inspection_path(repo_path, worktree_path)
                else:
                    await asyncio.to_thread(shutil.rmtree, worktree_path, True)
            if await asyncio.to_thread(repo_path.is_dir):
                await self._run_git(repo_path, "worktree", "prune")

    async def _remove_inspection_path(self, repo_path: Path, worktree_path: Path) -> None:
        result = await execute_git(
            repo_path,
            "worktree",
            "remove",
            "--force",
            str(worktree_path),
        )
        if not result.ok and await asyncio.to_thread(worktree_path.exists):
            await asyncio.to_thread(shutil.rmtree, worktree_path, True)

    async def get_diff(
        self,
        slug: str,
        card_code: str,
        *,
        base_branch: str = "main",
    ) -> str:
        """Return the card worktree diff relative to the base branch."""
        _validate_name("project slug", slug)
        _validate_name("card code", card_code)
        _validate_branch_name("base branch", base_branch)

        worktree_path = self._worktree_path(slug, card_code)
        if not await asyncio.to_thread(worktree_path.is_dir):
            raise WorktreeError(f"Worktree not found: {worktree_path}")
        return await self._run_git(worktree_path, "diff", base_branch)

    async def get_head_sha(self, worktree_path: Path) -> str:
        """Read the current HEAD commit SHA from a worktree."""
        if not await asyncio.to_thread(worktree_path.is_dir):
            raise WorktreeError(f"Worktree not found: {worktree_path}")
        sha = (await self._run_git(worktree_path, "rev-parse", "HEAD")).strip()
        if not sha:
            raise WorktreeError(f"Unable to resolve HEAD in {worktree_path}")
        return sha

    async def remove_worktree(
        self,
        slug: str,
        card_code: str,
        *,
        delete_branch: bool = True,
        source: str | None = None,
    ) -> None:
        """Remove a card worktree, optionally keeping its local branch."""
        _validate_name("project slug", slug)
        _validate_name("card code", card_code)

        repo_path = self._resolve_repo_path(slug, source)
        branch_name = self._branch_name(card_code)
        worktree_path = self._worktree_path(slug, card_code)
        async with self._lock_for(slug):
            if not repo_path.is_dir():
                if worktree_path.exists():
                    raise WorktreeError(
                        f"Repository missing for existing worktree: {worktree_path}"
                    )
                return
            if worktree_path.exists():
                await self._run_git(
                    repo_path,
                    "worktree",
                    "remove",
                    "--force",
                    str(worktree_path),
                )
            await self._run_git(repo_path, "worktree", "prune")
            if delete_branch and await self._ref_exists(
                repo_path, f"refs/heads/{branch_name}"
            ):
                await self._run_git(repo_path, "branch", "-D", branch_name)

    async def is_default_branch_dirty(
        self,
        slug: str,
        source: str,
        *,
        default_branch: str,
    ) -> bool:
        """Return True when the checked-out default branch has local changes."""
        _validate_name("project slug", slug)
        _validate_branch_name("default branch", default_branch)
        repo_path = self._require_local_repo(source)
        current = await self._current_branch(repo_path)
        if current == default_branch:
            return await self._worktree_has_changes(repo_path)
        existing = await self._worktree_for_branch(repo_path, default_branch)
        if existing is not None:
            return await self._worktree_has_changes(existing)
        return False

    async def merge_card_branch(
        self,
        slug: str,
        source: str,
        branch_name: str,
        *,
        default_branch: str,
    ) -> None:
        """Merge a card branch into default_branch without switching local branches."""
        _validate_name("project slug", slug)
        _validate_branch_name("card branch", branch_name)
        _validate_branch_name("default branch", default_branch)
        repo_path = self._require_local_repo(source)

        async with self._lock_for(slug):
            if not await self._ref_exists(
                repo_path, f"refs/heads/{branch_name}"
            ):
                raise BranchApprovalError(
                    f"Card branch {branch_name!r} not found in local repository"
                )
            current = await self._current_branch(repo_path)
            if current == default_branch:
                await self._ensure_clean_worktree(repo_path, default_branch)
                await self._merge_into_worktree(
                    repo_path,
                    branch_name=branch_name,
                    default_branch=default_branch,
                )
                return

            existing = await self._worktree_for_branch(repo_path, default_branch)
            if existing is not None:
                await self._ensure_clean_worktree(existing, default_branch)
                await self._merge_into_worktree(
                    existing,
                    branch_name=branch_name,
                    default_branch=default_branch,
                )
                return

            await self._merge_in_temporary_worktree(
                repo_path,
                slug=slug,
                branch_name=branch_name,
                default_branch=default_branch,
            )

    async def _merge_in_temporary_worktree(
        self,
        repo_path: Path,
        *,
        slug: str,
        branch_name: str,
        default_branch: str,
    ) -> None:
        merge_path = self._workspaces_root / slug / "worktrees" / "merge-tmp"
        await asyncio.to_thread(merge_path.parent.mkdir, parents=True, exist_ok=True)
        await self._run_git(repo_path, "worktree", "prune")
        if merge_path.exists():
            await self._run_git(
                repo_path,
                "worktree",
                "remove",
                "--force",
                str(merge_path),
            )
        try:
            added = await execute_git(
                repo_path,
                "worktree",
                "add",
                str(merge_path),
                default_branch,
            )
            if not added.ok:
                raise BranchApprovalError(
                    f"Unable to prepare merge worktree for {default_branch!r}: "
                    f"{added.stderr.strip() or added.stdout.strip()}"
                )
            await self._ensure_clean_worktree(merge_path, default_branch)
            await self._merge_into_worktree(
                merge_path,
                branch_name=branch_name,
                default_branch=default_branch,
            )
        finally:
            if merge_path.exists():
                removed = await execute_git(
                    repo_path,
                    "worktree",
                    "remove",
                    "--force",
                    str(merge_path),
                )
                if not removed.ok:
                    shutil.rmtree(merge_path, ignore_errors=True)
            await self._run_git(repo_path, "worktree", "prune")

    async def _ensure_clean_worktree(self, worktree_path: Path, branch: str) -> None:
        if await self._worktree_has_changes(worktree_path):
            raise WorkingTreeDirtyError(branch)

    @staticmethod
    async def _worktree_has_changes(worktree_path: Path) -> bool:
        result = await execute_git(worktree_path, "status", "--porcelain")
        if not result.ok:
            raise BranchApprovalError(result.failure_message())
        return bool(result.stdout.strip())

    async def _merge_into_worktree(
        self,
        worktree_path: Path,
        *,
        branch_name: str,
        default_branch: str,
    ) -> None:
        result = await execute_git(
            worktree_path,
            *identity_args(),
            "merge",
            "--no-edit",
            branch_name,
        )
        if result.ok:
            return
        await execute_git(worktree_path, "merge", "--abort")
        detail = result.stderr.strip() or result.stdout.strip()
        raise BranchApprovalError(
            f"Failed to merge {branch_name!r} into {default_branch!r}: {detail}"
        )

    async def _current_branch(self, repo_path: Path) -> str | None:
        result = await execute_git(repo_path, "symbolic-ref", "--quiet", "--short", "HEAD")
        if not result.ok:
            return None
        branch = result.stdout.strip()
        return branch or None

    async def _worktree_for_branch(self, repo_path: Path, branch: str) -> Path | None:
        result = await execute_git(repo_path, "worktree", "list", "--porcelain")
        if not result.ok:
            raise WorktreeError(result.failure_message())
        current_path: Path | None = None
        for line in result.stdout.splitlines():
            if line.startswith("worktree "):
                current_path = Path(line.removeprefix("worktree ").strip())
            elif line.strip() == f"branch refs/heads/{branch}" and current_path is not None:
                return current_path
        return None

    def _lock_for(self, slug: str) -> asyncio.Lock:
        lock = self._locks.get(slug)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[slug] = lock
        return lock

    def _repo_path(self, slug: str) -> Path:
        return self._workspaces_root / slug / "repo.git"

    def _marker_path(self, slug: str) -> Path:
        return self._workspaces_root / slug / "local-repo.txt"

    def _remember_local_repo(self, slug: str, repo_path: Path) -> None:
        self._local_repos[slug] = repo_path
        marker = self._marker_path(slug)
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(repo_path), encoding="utf-8")

    def _clear_local_repo(self, slug: str) -> None:
        self._local_repos.pop(slug, None)
        self._marker_path(slug).unlink(missing_ok=True)

    def _known_repo_path(self, slug: str) -> Path:
        cached = self._local_repos.get(slug)
        if cached is not None:
            return cached
        marker = self._marker_path(slug)
        if marker.is_file():
            raw = marker.read_text(encoding="utf-8").strip()
            if raw:
                candidate = Path(raw)
                if candidate.is_dir():
                    self._local_repos[slug] = candidate
                    return candidate
        return self._repo_path(slug)

    def _resolve_repo_path(self, slug: str, source: str | None) -> Path:
        if source is None:
            return self._known_repo_path(slug)
        resolved, _ = self._resolve_source(slug, source)
        return resolved

    def _resolve_source(self, slug: str, source: str) -> tuple[Path, bool]:
        stripped = source.strip()
        if not stripped:
            raise WorktreeError("Repository URL must not be blank")
        if is_remote_git_url(stripped):
            return self._repo_path(slug), False
        candidate = Path(stripped)
        root = self._projects_root.resolve()
        resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
        if resolved != root and resolved.is_relative_to(root):
            return resolved, True
        raise InvalidProjectDirectoryError(
            f"Project directory path escapes PROJECTS_ROOT: {source!r}"
        )

    def _require_local_repo(self, source: str) -> Path:
        stripped = source.strip()
        if not stripped or is_remote_git_url(stripped):
            raise BranchApprovalError(
                "Merge approval requires a local project directory under PROJECTS_ROOT"
            )
        candidate = Path(stripped)
        root = self._projects_root.resolve()
        resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()
        if resolved == root or not resolved.is_relative_to(root):
            raise BranchApprovalError(
                "Merge approval requires a local project directory under PROJECTS_ROOT"
            )
        if not resolved.is_dir():
            raise BranchApprovalError(f"Local project repository not found: {resolved}")
        return resolved

    async def _is_git_worktree_root(self, repo_path: Path) -> bool:
        if not await asyncio.to_thread((repo_path / ".git").exists):
            return False
        result = await execute_git(repo_path, "rev-parse", "--is-inside-work-tree")
        return result.ok and result.stdout.strip() == "true"

    def _worktree_path(self, slug: str, card_code: str) -> Path:
        return self._workspaces_root / slug / "worktrees" / card_code.lower()

    @staticmethod
    def _branch_name(card_code: str) -> str:
        return f"kumido/{card_code.lower()}"

    @staticmethod
    def _ensure_exclude(repo_path: Path) -> None:
        dot_git = repo_path / ".git"
        if dot_git.is_dir():
            exclude_path = dot_git / "info" / "exclude"
        else:
            exclude_path = repo_path / "info" / "exclude"
        try:
            exclude_path.parent.mkdir(parents=True, exist_ok=True)
            existing = (
                exclude_path.read_text(encoding="utf-8") if exclude_path.exists() else ""
            )
            entries = {line.strip() for line in existing.splitlines()}
            if _EXCLUDE_ENTRY in entries or ".kumido" in entries:
                return
            separator = "" if not existing or existing.endswith("\n") else "\n"
            exclude_path.write_text(
                f"{existing}{separator}{_EXCLUDE_ENTRY}\n",
                encoding="utf-8",
            )
        except OSError as exc:
            raise WorktreeError(
                f"Unable to update git exclude file {exclude_path}: {exc}"
            ) from exc

    async def _ref_exists(self, repo_path: Path, ref: str) -> bool:
        try:
            await self._run_git(repo_path, "rev-parse", "--verify", "--quiet", ref)
        except WorktreeError:
            return False
        return True

    @staticmethod
    async def _run_git(cwd: Path | None, *args: str) -> str:
        result = await execute_git(cwd, *args)
        if not result.ok:
            raise WorktreeError(result.failure_message())
        return result.stdout
