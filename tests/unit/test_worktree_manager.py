"""Tests for GitWorktreeManager using temporary local git repositories."""

import subprocess
from pathlib import Path

import pytest

from src.domain.errors import InvalidProjectDirectoryError, WorkingTreeDirtyError, WorktreeError
from src.infrastructure.git.worktree_manager import GitWorktreeManager


def _git(cwd: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout


def _create_repo(repo: Path) -> Path:
    repo.mkdir(parents=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Kumido Test")
    _git(repo, "config", "user.email", "test@kumido.local")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "README.md").write_text("base line\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "initial commit")
    return repo


def _create_source_repo(root: Path) -> Path:
    return _create_repo(root / "source-repo")


def _commit_all(worktree: Path, message: str) -> None:
    _git(
        worktree,
        "-c",
        "user.name=Kumido Test",
        "-c",
        "user.email=test@kumido.local",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-am",
        message,
    )


async def test_parallel_card_worktrees_are_isolated_and_hide_kumido_metadata(
    tmp_path: Path,
) -> None:
    source_repo = _create_source_repo(tmp_path)
    main_sha = _git(source_repo, "rev-parse", "main").strip()
    manager = GitWorktreeManager(tmp_path / "workspaces")

    repo_path = await manager.ensure_repo(
        "demo",
        source_repo.as_uri(),
        default_branch="main",
    )
    assert repo_path == tmp_path / "workspaces" / "demo" / "repo.git"

    card_one = await manager.create_worktree("demo", "KMD-1")
    card_two = await manager.create_worktree("demo", "KMD-2")

    assert card_one.branch_name == "kumido/kmd-1"
    assert card_two.branch_name == "kumido/kmd-2"
    expected_worktrees = tmp_path / "workspaces" / "demo" / "worktrees"
    assert card_one.worktree_path == expected_worktrees / "kmd-1"
    assert card_two.worktree_path == expected_worktrees / "kmd-2"

    (card_one.worktree_path / "card-one.txt").write_text("one\n", encoding="utf-8")
    (card_two.worktree_path / "card-two.txt").write_text("two\n", encoding="utf-8")
    metadata = card_one.worktree_path / ".kumido"
    metadata.mkdir()
    (metadata / "handoff.json").write_text("{}", encoding="utf-8")

    assert not (card_two.worktree_path / "card-one.txt").exists()
    assert not (card_one.worktree_path / "card-two.txt").exists()

    status_one = _git(card_one.worktree_path, "status", "--porcelain")
    assert "card-one.txt" in status_one
    assert ".kumido" not in status_one
    exclude_text = (repo_path / "info" / "exclude").read_text(encoding="utf-8")
    assert ".kumido/" in exclude_text

    assert _git(source_repo, "rev-parse", "main").strip() == main_sha
    assert _git(repo_path, "rev-parse", "refs/heads/main").strip() == main_sha
    assert (
        _git(card_one.worktree_path, "branch", "--show-current").strip()
        == "kumido/kmd-1"
    )


async def test_diff_head_sha_cleanup_and_fetch(tmp_path: Path) -> None:
    source_repo = _create_source_repo(tmp_path)
    manager = GitWorktreeManager(tmp_path / "workspaces")
    await manager.ensure_repo("demo", source_repo.as_uri(), default_branch="main")

    card = await manager.create_worktree("demo", "KMD-12")
    initial_sha = await manager.get_head_sha(card.worktree_path)
    assert initial_sha == _git(source_repo, "rev-parse", "main").strip()

    readme = card.worktree_path / "README.md"
    readme.write_text("base line\nchanged line\n", encoding="utf-8")
    _commit_all(card.worktree_path, "change readme")

    new_sha = await manager.get_head_sha(card.worktree_path)
    assert new_sha != initial_sha
    diff = await manager.get_diff("demo", "KMD-12", base_branch="main")
    assert "+changed line" in diff

    readme.write_text("base line\nchanged line\nmore\n", encoding="utf-8")
    uncommitted_diff = await manager.get_diff("demo", "KMD-12", base_branch="main")
    assert "+more" in uncommitted_diff

    assert _git(source_repo, "rev-parse", "main").strip() == initial_sha

    # Re-fetching upstream must preserve the card branch and existing worktree.
    await manager.ensure_repo("demo", source_repo.as_uri(), default_branch="main")
    reused = await manager.create_worktree("demo", "KMD-12", base_branch="main")
    assert reused.worktree_path == card.worktree_path
    assert await manager.get_head_sha(reused.worktree_path) == new_sha

    await manager.remove_worktree("demo", "KMD-12")
    assert not card.worktree_path.exists()
    assert _git(card.repo_path, "branch", "--list", "kumido/kmd-12").strip() == ""
    assert _git(source_repo, "rev-parse", "main").strip() == initial_sha

    await manager.remove_worktree("demo", "KMD-12")

    (source_repo / "NEW.md").write_text("upstream\n", encoding="utf-8")
    _git(source_repo, "add", "NEW.md")
    _git(source_repo, "commit", "-m", "upstream change")
    upstream_sha = _git(source_repo, "rev-parse", "main").strip()

    await manager.ensure_repo("demo", source_repo.as_uri(), default_branch="main")
    next_card = await manager.create_worktree("demo", "KMD-13")
    assert await manager.get_head_sha(next_card.worktree_path) == upstream_sha


async def test_local_directory_worktree_uses_repo_in_place(tmp_path: Path) -> None:
    projects_root = tmp_path / "projects"
    repo = _create_repo(projects_root / "demo-app")
    main_sha = _git(repo, "rev-parse", "main").strip()
    manager = GitWorktreeManager(tmp_path / "workspaces", projects_root)

    repo_path = await manager.ensure_repo("demo", "demo-app", default_branch="main")
    assert repo_path == repo
    assert not (tmp_path / "workspaces" / "demo" / "repo.git").exists()

    card = await manager.create_worktree("demo", "KMD-7", base_branch="main")
    assert card.branch_name == "kumido/kmd-7"
    assert card.worktree_path == tmp_path / "workspaces" / "demo" / "worktrees" / "kmd-7"
    assert _git(repo, "branch", "--show-current").strip() == "main"
    assert _git(repo, "rev-parse", "main").strip() == main_sha
    assert ".kumido/" in (repo / ".git" / "info" / "exclude").read_text(encoding="utf-8")

    (card.worktree_path / "feature.txt").write_text("feature\n", encoding="utf-8")
    _git(card.worktree_path, "add", "feature.txt")
    _commit_all(card.worktree_path, "add feature")

    card_sha = await manager.get_head_sha(card.worktree_path)
    assert card_sha == _git(repo, "rev-parse", "refs/heads/kumido/kmd-7").strip()
    assert _git(repo, "branch", "--show-current").strip() == "main"
    assert _git(repo, "rev-parse", "main").strip() == main_sha
    diff = await manager.get_diff("demo", "KMD-7", base_branch="main")
    assert "+feature" in diff

    await manager.remove_worktree(
        "demo",
        "KMD-7",
        delete_branch=False,
        source="demo-app",
    )
    assert not card.worktree_path.exists()
    assert _git(repo, "branch", "--list", "kumido/kmd-7").strip() != ""
    assert _git(repo, "branch", "--show-current").strip() == "main"

    await manager.remove_worktree(
        "demo",
        "KMD-7",
        delete_branch=True,
        source="demo-app",
    )
    assert _git(repo, "branch", "--list", "kumido/kmd-7").strip() == ""
    assert _git(repo, "rev-parse", "main").strip() == main_sha


async def test_merge_local_card_branch_when_default_branch_is_checked_out(
    tmp_path: Path,
) -> None:
    projects_root = tmp_path / "projects"
    repo = _create_repo(projects_root / "demo-app")
    manager = GitWorktreeManager(tmp_path / "workspaces", projects_root)
    await manager.ensure_repo("demo", "demo-app", default_branch="main")
    card = await manager.create_worktree("demo", "KMD-3", base_branch="main")

    (card.worktree_path / "README.md").write_text("base line\nmerged line\n", encoding="utf-8")
    _commit_all(card.worktree_path, "change readme")
    card_sha = await manager.get_head_sha(card.worktree_path)

    assert (
        await manager.is_default_branch_dirty("demo", "demo-app", default_branch="main")
        is False
    )
    await manager.merge_card_branch(
        "demo",
        "demo-app",
        "kumido/kmd-3",
        default_branch="main",
    )

    assert _git(repo, "branch", "--show-current").strip() == "main"
    assert "merged line" in (repo / "README.md").read_text(encoding="utf-8")
    assert _git(repo, "rev-parse", "main").strip() == card_sha
    assert not (tmp_path / "workspaces" / "demo" / "worktrees" / "merge-tmp").exists()


async def test_merge_local_card_branch_uses_temp_worktree_when_on_other_branch(
    tmp_path: Path,
) -> None:
    projects_root = tmp_path / "projects"
    repo = _create_repo(projects_root / "demo-app")
    manager = GitWorktreeManager(tmp_path / "workspaces", projects_root)
    await manager.ensure_repo("demo", "demo-app", default_branch="main")
    card = await manager.create_worktree("demo", "KMD-4", base_branch="main")
    (card.worktree_path / "README.md").write_text("base line\nmerged line\n", encoding="utf-8")
    _commit_all(card.worktree_path, "change readme")
    card_sha = await manager.get_head_sha(card.worktree_path)

    _git(repo, "checkout", "-b", "other-branch")
    assert (
        await manager.is_default_branch_dirty("demo", "demo-app", default_branch="main")
        is False
    )

    await manager.merge_card_branch(
        "demo",
        "demo-app",
        "kumido/kmd-4",
        default_branch="main",
    )

    assert _git(repo, "branch", "--show-current").strip() == "other-branch"
    assert _git(repo, "rev-parse", "main").strip() == card_sha
    assert "merged line" in _git(repo, "show", "main:README.md")
    assert not (tmp_path / "workspaces" / "demo" / "worktrees" / "merge-tmp").exists()


async def test_merge_local_card_branch_rejects_dirty_default_branch(
    tmp_path: Path,
) -> None:
    projects_root = tmp_path / "projects"
    repo = _create_repo(projects_root / "demo-app")
    manager = GitWorktreeManager(tmp_path / "workspaces", projects_root)
    await manager.ensure_repo("demo", "demo-app", default_branch="main")
    card = await manager.create_worktree("demo", "KMD-5", base_branch="main")
    (card.worktree_path / "README.md").write_text("base line\nmerged line\n", encoding="utf-8")
    _commit_all(card.worktree_path, "change readme")
    main_sha = _git(repo, "rev-parse", "main").strip()
    (repo / "README.md").write_text("dirty local edit\n", encoding="utf-8")

    assert (
        await manager.is_default_branch_dirty("demo", "demo-app", default_branch="main")
        is True
    )
    with pytest.raises(WorkingTreeDirtyError):
        await manager.merge_card_branch(
            "demo",
            "demo-app",
            "kumido/kmd-5",
            default_branch="main",
        )

    assert _git(repo, "rev-parse", "main").strip() == main_sha
    assert (repo / "README.md").read_text(encoding="utf-8") == "dirty local edit\n"


async def test_local_repo_rejects_paths_outside_projects_root(tmp_path: Path) -> None:
    projects_root = tmp_path / "projects"
    projects_root.mkdir()
    outside = _create_repo(tmp_path / "outside-repo")
    manager = GitWorktreeManager(tmp_path / "workspaces", projects_root)

    with pytest.raises(InvalidProjectDirectoryError):
        await manager.ensure_repo("demo", str(outside), default_branch="main")
    with pytest.raises(InvalidProjectDirectoryError):
        await manager.ensure_repo("demo", "../outside-repo", default_branch="main")


async def test_inspection_worktree_is_detached_and_leaves_branches_untouched(
    tmp_path: Path,
) -> None:
    source_repo = _create_repo(tmp_path / "source-repo")
    main_sha = _git(source_repo, "rev-parse", "main").strip()
    _git(source_repo, "checkout", "-b", "feature-only")
    (source_repo / "README.md").write_text("feature line\n", encoding="utf-8")
    _git(source_repo, "commit", "-am", "feature commit")
    _git(source_repo, "checkout", "main")
    branches_before = _git(
        source_repo, "for-each-ref", "--format=%(refname:short)", "refs/heads"
    )

    manager = GitWorktreeManager(tmp_path / "workspaces")
    source = source_repo.as_uri()
    await manager.ensure_repo("demo", source, default_branch="main")
    worktree = await manager.create_inspection_worktree(
        "demo",
        "plan-abc123",
        source=source,
        default_branch="main",
    )

    assert worktree == tmp_path / "workspaces" / "demo" / "worktrees" / "plan-abc123"
    assert _git(worktree, "rev-parse", "--abbrev-ref", "HEAD").strip() == "HEAD"
    assert _git(worktree, "rev-parse", "HEAD").strip() == main_sha
    assert "feature line" not in (worktree / "README.md").read_text(encoding="utf-8")
    metadata = worktree / ".kumido"
    metadata.mkdir()
    (metadata / "plan.json").write_text('{"summary": "x"}', encoding="utf-8")
    assert _git(worktree, "status", "--porcelain").strip() == ""

    await manager.remove_inspection_worktree(
        "demo",
        "plan-abc123",
        source=source,
    )

    assert not worktree.exists()
    assert (
        _git(
            tmp_path / "workspaces" / "demo" / "repo.git",
            "for-each-ref",
            "--format=%(refname:short)",
            "refs/heads",
        )
        == branches_before
    )

    with pytest.raises(WorktreeError, match="Default branch"):
        await manager.create_inspection_worktree(
            "demo",
            "plan-missing",
            source=source,
            default_branch="missing",
        )


async def test_rejects_unsafe_slug_and_card_code(tmp_path: Path) -> None:
    manager = GitWorktreeManager(tmp_path / "workspaces")

    with pytest.raises(WorktreeError, match="Invalid project slug"):
        await manager.create_worktree("../escape", "KMD-1")
    with pytest.raises(WorktreeError, match="Invalid card code"):
        await manager.create_worktree("demo", "../KMD-1")
