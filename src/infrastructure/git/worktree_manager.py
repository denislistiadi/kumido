"""Manage isolated git worktrees backed by a mirror repository."""

import asyncio
import os
import re
import shutil
from pathlib import Path

from src.domain.errors import WorktreeError
from src.domain.ports.worktree import WorktreeInfo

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

    def __init__(self, workspaces_root: Path) -> None:
        self._workspaces_root = workspaces_root
        self._locks: dict[str, asyncio.Lock] = {}

    async def ensure_repo(
        self,
        slug: str,
        repo_url: str,
        *,
        default_branch: str = "main",
    ) -> Path:
        """Clone the project mirror once and fetch updates on later calls."""
        _validate_name("project slug", slug)
        _validate_branch_name("default branch", default_branch)
        if not repo_url.strip():
            raise WorktreeError("Repository URL must not be blank")

        repo_path = self._repo_path(slug)
        async with self._lock_for(slug):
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

        repo_path = self._repo_path(slug)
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
        if not worktree_path.is_dir():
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

    async def remove_worktree(self, slug: str, card_code: str) -> None:
        """Remove a card worktree and its branch without touching base branches."""
        _validate_name("project slug", slug)
        _validate_name("card code", card_code)

        repo_path = self._repo_path(slug)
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
            if await self._ref_exists(repo_path, f"refs/heads/{branch_name}"):
                await self._run_git(repo_path, "branch", "-D", branch_name)

    def _lock_for(self, slug: str) -> asyncio.Lock:
        lock = self._locks.get(slug)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[slug] = lock
        return lock

    def _repo_path(self, slug: str) -> Path:
        return self._workspaces_root / slug / "repo.git"

    def _worktree_path(self, slug: str, card_code: str) -> Path:
        return self._workspaces_root / slug / "worktrees" / card_code.lower()

    @staticmethod
    def _branch_name(card_code: str) -> str:
        return f"kumido/{card_code.lower()}"

    @staticmethod
    def _ensure_exclude(repo_path: Path) -> None:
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
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        try:
            process = await asyncio.create_subprocess_exec(
                "git",
                *args,
                cwd=str(cwd) if cwd is not None else None,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
            )
        except OSError as exc:
            raise WorktreeError(f"Unable to start git: {exc}") from exc

        stdout_bytes, stderr_bytes = await process.communicate()
        if process.returncode != 0:
            command = " ".join(("git", *args))
            stderr = stderr_bytes.decode("utf-8", errors="replace").strip()
            raise WorktreeError(
                f"Command failed ({process.returncode}): {command}: {stderr}"
            )
        return stdout_bytes.decode("utf-8", errors="replace")
