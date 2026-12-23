"""Worktree contract used by application use cases to isolate card work."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True, slots=True)
class WorktreeInfo:
    """Paths and branch that identify an isolated card workspace."""

    repo_path: Path
    worktree_path: Path
    branch_name: str


class WorktreeManager(Protocol):
    """Provision isolated git worktrees without touching the default branch."""

    async def ensure_repo(
        self,
        slug: str,
        repo_url: str,
        *,
        default_branch: str = "main",
    ) -> Path: ...

    async def create_worktree(
        self,
        slug: str,
        card_code: str,
        *,
        base_branch: str = "main",
    ) -> WorktreeInfo: ...

    async def create_inspection_worktree(
        self,
        slug: str,
        worktree_key: str,
        *,
        source: str,
        default_branch: str = "main",
    ) -> Path: ...

    async def remove_inspection_worktree(
        self,
        slug: str,
        worktree_key: str,
        *,
        source: str,
    ) -> None: ...

    async def get_diff(
        self,
        slug: str,
        card_code: str,
        *,
        base_branch: str = "main",
    ) -> str: ...

    async def get_head_sha(self, worktree_path: Path) -> str: ...

    async def remove_worktree(
        self,
        slug: str,
        card_code: str,
        *,
        delete_branch: bool = True,
        source: str | None = None,
    ) -> None: ...


class LocalBranchApprover(Protocol):
    """Inspect and merge card branches inside local project repositories."""

    async def is_default_branch_dirty(
        self,
        slug: str,
        source: str,
        *,
        default_branch: str,
    ) -> bool: ...

    async def merge_card_branch(
        self,
        slug: str,
        source: str,
        branch_name: str,
        *,
        default_branch: str,
    ) -> None: ...
