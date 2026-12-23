"""Unit tests for local project directory discovery and Git initialization."""

import subprocess
from pathlib import Path

import pytest

from src.domain.errors import InvalidProjectDirectoryError
from src.infrastructure.git.directory_service import ProjectDirectoryService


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


def _create_repo(root: Path, name: str, *, commit: bool = True) -> Path:
    repo = root / name
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Kumido Test")
    _git(repo, "config", "user.email", "test@kumido.local")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    if commit:
        _git(repo, "add", "README.md")
        _git(repo, "commit", "-m", "initial commit")
    return repo


async def test_list_directories_skips_hidden_and_node_modules(tmp_path: Path) -> None:
    projects_root = tmp_path / "projects"
    projects_root.mkdir()
    (projects_root / ".hidden").mkdir()
    (projects_root / "node_modules").mkdir()
    plain = projects_root / "plain-app"
    plain.mkdir()
    (plain / "index.txt").write_text("plain\n", encoding="utf-8")
    _create_repo(projects_root, "clean-repo")
    dirty_repo = _create_repo(projects_root, "dirty-repo")
    (dirty_repo / "README.md").write_text("changed\n", encoding="utf-8")

    service = ProjectDirectoryService(projects_root)
    directories = await service.list_directories()

    assert [directory.name for directory in directories] == [
        "clean-repo",
        "dirty-repo",
        "plain-app",
    ]
    by_name = {directory.name: directory for directory in directories}

    clean = by_name["clean-repo"]
    assert clean.path == "clean-repo"
    assert clean.is_git_repo is True
    assert clean.default_branch == "main"
    assert clean.has_commits is True
    assert clean.is_dirty is False

    dirty = by_name["dirty-repo"]
    assert dirty.is_git_repo is True
    assert dirty.has_commits is True
    assert dirty.is_dirty is True

    plain_item = by_name["plain-app"]
    assert plain_item.path == "plain-app"
    assert plain_item.is_git_repo is False
    assert plain_item.default_branch is None
    assert plain_item.has_commits is False
    assert plain_item.is_dirty is False


async def test_list_directories_returns_empty_when_projects_root_is_missing(
    tmp_path: Path,
) -> None:
    service = ProjectDirectoryService(tmp_path / "missing-projects")

    assert await service.list_directories() == []


async def test_init_git_creates_repository_and_initial_commit(tmp_path: Path) -> None:
    projects_root = tmp_path / "projects"
    folder = projects_root / "new-app"
    folder.mkdir(parents=True)
    (folder / "README.md").write_text("new project\n", encoding="utf-8")
    service = ProjectDirectoryService(projects_root)

    initialized = await service.init_git("new-app")

    assert initialized.name == "new-app"
    assert initialized.path == "new-app"
    assert initialized.is_git_repo is True
    assert initialized.default_branch == "main"
    assert initialized.has_commits is True
    assert initialized.is_dirty is False
    assert (folder / ".git").is_dir()
    assert _git(folder, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    assert _git(folder, "status", "--porcelain").strip() == ""
    assert _git(folder, "ls-files").strip() == "README.md"

    again = await service.init_git("new-app")

    assert again == initialized
    assert _git(folder, "rev-list", "--count", "HEAD").strip() == "1"


async def test_init_git_allows_empty_folder_and_repo_without_commits(tmp_path: Path) -> None:
    projects_root = tmp_path / "projects"
    empty_folder = projects_root / "empty-app"
    empty_folder.mkdir(parents=True)
    unborn_repo = _create_repo(projects_root, "unborn-repo", commit=False)
    service = ProjectDirectoryService(projects_root)

    empty_result = await service.init_git("empty-app")
    unborn_result = await service.init_git("unborn-repo")

    assert empty_result.is_git_repo is True
    assert empty_result.default_branch == "main"
    assert empty_result.has_commits is True
    assert empty_result.is_dirty is False
    assert _git(empty_folder, "rev-list", "--count", "HEAD").strip() == "1"

    assert unborn_result.is_git_repo is True
    assert unborn_result.default_branch == "main"
    assert unborn_result.has_commits is True
    assert unborn_result.is_dirty is False
    assert _git(unborn_repo, "rev-list", "--count", "HEAD").strip() == "1"


async def test_directory_operations_reject_path_traversal(tmp_path: Path) -> None:
    projects_root = tmp_path / "projects"
    projects_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    service = ProjectDirectoryService(projects_root)

    with pytest.raises(InvalidProjectDirectoryError):
        await service.init_git("../outside")
    with pytest.raises(InvalidProjectDirectoryError):
        await service.init_git(str(outside))
    with pytest.raises(InvalidProjectDirectoryError):
        await service.inspect_directory("nested/../../outside")
    with pytest.raises(InvalidProjectDirectoryError):
        await service.init_git("missing-folder")
    with pytest.raises(InvalidProjectDirectoryError):
        await service.inspect_directory("   ")

    assert not (outside / ".git").exists()
