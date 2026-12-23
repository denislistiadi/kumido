"""Unit tests for application use cases backed by in-memory fake ports."""

from pathlib import Path
from uuid import UUID, uuid4

import pytest

from src.application import (
    ApproveCardUseCase,
    CancelRunUseCase,
    CreateCardUseCase,
    CreateProjectUseCase,
    InitProjectGitUseCase,
    ListProjectDirectoriesUseCase,
    MoveCardUseCase,
)
from src.domain.approval import ApproveMode
from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.entities.project import Project
from src.domain.errors import (
    CardBlockedError,
    CardNotFoundError,
    InvalidInputError,
    InvalidTransitionError,
    ProjectNotFoundError,
    RunNotCancellableError,
    RunNotFoundError,
    WorkingTreeDirtyError,
)
from src.domain.ports.project_directories import ProjectDirectoryInfo
from src.domain.state_machine import WorkflowStateMachine
from src.infrastructure.config_loader import YAMLConfigLoader

CONFIGS_DIR = Path(__file__).resolve().parents[2] / "configs"


class FakeProjectRepository:
    def __init__(self) -> None:
        self.projects: dict[UUID, Project] = {}

    async def get_by_id(self, project_id: UUID) -> Project | None:
        return self.projects.get(project_id)

    async def get_by_slug(self, slug: str) -> Project | None:
        return next((item for item in self.projects.values() if item.slug == slug), None)

    async def save(self, project: Project) -> Project:
        self.projects[project.id] = project
        return project

    async def list_all(self) -> list[Project]:
        return list(self.projects.values())


class FakeCardRepository:
    def __init__(self) -> None:
        self.cards: dict[UUID, Card] = {}
        self.allocated_codes: list[tuple[UUID, str]] = []
        self._next_sequence = 1

    async def get_by_id(self, card_id: UUID) -> Card | None:
        return self.cards.get(card_id)

    async def next_card_code(self, project_id: UUID) -> str:
        code = f"KMD-{self._next_sequence}"
        self._next_sequence += 1
        self.allocated_codes.append((project_id, code))
        return code

    async def save(self, card: Card) -> Card:
        self.cards[card.id] = card
        return card

    async def list_by_project(self, project_id: UUID) -> list[Card]:
        return [card for card in self.cards.values() if card.project_id == project_id]


class FakeAgentRunRepository:
    def __init__(self) -> None:
        self.runs: dict[UUID, AgentRun] = {}

    async def get_by_id(self, run_id: UUID) -> AgentRun | None:
        return self.runs.get(run_id)

    async def save(self, run: AgentRun) -> AgentRun:
        self.runs[run.id] = run
        return run

    async def list_by_card(self, card_id: UUID) -> list[AgentRun]:
        return [run for run in self.runs.values() if run.card_id == card_id]

    async def list_by_status(self, status: AgentRunStatus) -> list[AgentRun]:
        return [run for run in self.runs.values() if run.status == status]


class FakeAuditEventRepository:
    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> AuditEvent:
        self.events.append(event)
        return event

    async def list_by_card(self, card_id: UUID) -> list[AuditEvent]:
        return [event for event in self.events if event.card_id == card_id]


class FakeJobQueue:
    def __init__(self) -> None:
        self.enqueued_agent_runs: list[tuple[UUID, str]] = []
        self.cancelled_runs: list[UUID] = []
        self.cleanup_cards: list[UUID] = []
        self.cleanup_keep_branch: list[bool] = []
        self.enqueued_plans: list[UUID] = []

    async def enqueue_agent_run(self, card_id: UUID, role_id: str) -> None:
        self.enqueued_agent_runs.append((card_id, role_id))

    async def enqueue_planner_run(self, plan_id: UUID) -> None:
        self.enqueued_plans.append(plan_id)

    async def request_cancel(self, run_id: UUID) -> None:
        self.cancelled_runs.append(run_id)

    async def enqueue_worktree_cleanup(
        self,
        card_id: UUID,
        *,
        keep_branch: bool = False,
    ) -> None:
        self.cleanup_cards.append(card_id)
        self.cleanup_keep_branch.append(keep_branch)


class FakeProjectDirectoryGateway:
    def __init__(self, directory: ProjectDirectoryInfo | None = None) -> None:
        self.directory = directory
        self.inspected: list[str] = []
        self.initialized: list[str] = []
        self.listed = 0

    async def list_directories(self) -> list[ProjectDirectoryInfo]:
        self.listed += 1
        return [self.directory] if self.directory is not None else []

    async def inspect_directory(self, path: str) -> ProjectDirectoryInfo:
        self.inspected.append(path)
        if self.directory is None:
            raise AssertionError("unexpected inspect_directory call")
        return self.directory

    async def init_git(self, path: str) -> ProjectDirectoryInfo:
        self.initialized.append(path)
        if self.directory is None:
            raise AssertionError("unexpected init_git call")
        return self.directory


class FakeBranchApprover:
    def __init__(self, *, dirty: bool = False) -> None:
        self.dirty = dirty
        self.dirty_checks: list[tuple[str, str, str]] = []
        self.merges: list[tuple[str, str, str, str]] = []

    async def is_default_branch_dirty(
        self,
        slug: str,
        source: str,
        *,
        default_branch: str,
    ) -> bool:
        self.dirty_checks.append((slug, source, default_branch))
        return self.dirty

    async def merge_card_branch(
        self,
        slug: str,
        source: str,
        branch_name: str,
        *,
        default_branch: str,
    ) -> None:
        self.merges.append((slug, source, branch_name, default_branch))


def _state_machine() -> WorkflowStateMachine:
    workflow = YAMLConfigLoader(CONFIGS_DIR).load_workflow("engineering")
    return WorkflowStateMachine(workflow)


def _card(column_id: str = "backlog", **overrides: object) -> Card:
    values: dict[str, object] = {
        "id": uuid4(),
        "project_id": uuid4(),
        "code": "KMD-1",
        "title": "Export report",
        "brief": "Add CSV export.",
        "column_id": column_id,
    }
    values.update(overrides)
    return Card(**values)  # type: ignore[arg-type]


def _approval_use_case(
    card: Card,
    *,
    repo_url: str = "demo-app",
    default_branch: str = "main",
) -> tuple[
    ApproveCardUseCase,
    FakeJobQueue,
    FakeAuditEventRepository,
    FakeBranchApprover,
    FakeCardRepository,
]:
    projects = FakeProjectRepository()
    projects.projects[card.project_id] = Project(
        id=card.project_id,
        name="Demo",
        slug="demo",
        repo_url=repo_url,
        default_branch=default_branch,
    )
    cards = FakeCardRepository()
    cards.cards[card.id] = card
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    approver = FakeBranchApprover()
    use_case = ApproveCardUseCase(
        cards,
        projects,
        audits,
        queue,
        _state_machine(),
        approver,
    )
    return use_case, queue, audits, approver, cards


async def test_create_project_saves_and_records_audit() -> None:
    projects = FakeProjectRepository()
    audits = FakeAuditEventRepository()
    use_case = CreateProjectUseCase(projects, audits)

    project = await use_case.execute(
        "  Demo Project ",
        "demo",
        "git@example.com:demo.git",
        card_prefix="ops",
    )

    assert projects.projects[project.id] == project
    assert project.name == "Demo Project"
    assert project.slug == "demo"
    assert project.card_prefix == "OPS"
    assert project.next_card_seq == 1
    assert len(audits.events) == 1
    event = audits.events[0]
    assert event.actor == "human"
    assert event.event_type == "project.created"
    assert event.card_id is None
    assert event.metadata["project_id"] == str(project.id)
    assert event.metadata["slug"] == "demo"


async def test_create_project_rejects_blank_fields() -> None:
    use_case = CreateProjectUseCase(FakeProjectRepository(), FakeAuditEventRepository())

    with pytest.raises(InvalidInputError):
        await use_case.execute(" ", "demo", "git@example.com:demo.git")


async def test_create_project_validates_and_normalizes_local_directory() -> None:
    projects = FakeProjectRepository()
    audits = FakeAuditEventRepository()
    directories = FakeProjectDirectoryGateway(
        ProjectDirectoryInfo(
            name="demo-app",
            path="demo-app",
            is_git_repo=True,
            default_branch="main",
            has_commits=True,
            is_dirty=False,
        )
    )
    use_case = CreateProjectUseCase(projects, audits, directories)

    project = await use_case.execute("Demo App", "demo-app", " demo-app ")

    assert project.repo_url == "demo-app"
    assert directories.inspected == ["demo-app"]
    assert len(audits.events) == 1


@pytest.mark.parametrize(
    ("is_git_repo", "has_commits", "message"),
    [
        (False, False, "not a Git repository"),
        (True, False, "has no commits"),
    ],
)
async def test_create_project_rejects_unready_local_directory(
    is_git_repo: bool,
    has_commits: bool,
    message: str,
) -> None:
    projects = FakeProjectRepository()
    directories = FakeProjectDirectoryGateway(
        ProjectDirectoryInfo(
            name="demo-app",
            path="demo-app",
            is_git_repo=is_git_repo,
            default_branch="main" if is_git_repo else None,
            has_commits=has_commits,
            is_dirty=False,
        )
    )
    use_case = CreateProjectUseCase(
        projects,
        FakeAuditEventRepository(),
        directories,
    )

    with pytest.raises(InvalidInputError, match=message):
        await use_case.execute("Demo App", "demo-app", "demo-app")

    assert projects.projects == {}


async def test_create_project_remote_url_skips_directory_validation() -> None:
    projects = FakeProjectRepository()
    directories = FakeProjectDirectoryGateway()
    use_case = CreateProjectUseCase(projects, FakeAuditEventRepository(), directories)

    project = await use_case.execute(
        "Remote",
        "remote",
        "https://example.com/remote.git",
    )

    assert project.repo_url == "https://example.com/remote.git"
    assert directories.inspected == []


async def test_directory_use_cases_delegate_to_gateway() -> None:
    info = ProjectDirectoryInfo(
        name="demo-app",
        path="demo-app",
        is_git_repo=True,
        default_branch="main",
        has_commits=True,
        is_dirty=False,
    )
    directories = FakeProjectDirectoryGateway(info)

    listed = await ListProjectDirectoriesUseCase(directories).execute()
    initialized = await InitProjectGitUseCase(directories).execute("demo-app")

    assert listed == [info]
    assert initialized == info
    assert directories.listed == 1
    assert directories.initialized == ["demo-app"]


async def test_create_card_allocates_code_and_records_audit() -> None:
    project = Project(
        id=uuid4(),
        name="Demo",
        slug="demo",
        repo_url="git@example.com:demo.git",
    )
    projects = FakeProjectRepository()
    projects.projects[project.id] = project
    cards = FakeCardRepository()
    audits = FakeAuditEventRepository()
    use_case = CreateCardUseCase(projects, cards, audits, _state_machine())

    card = await use_case.execute(
        project.id,
        " Export report ",
        " Add CSV export. ",
        acceptance_criteria=[" returns 200 ", "", "rows filtered"],
    )

    assert cards.allocated_codes == [(project.id, "KMD-1")]
    assert card.code == "KMD-1"
    assert card.title == "Export report"
    assert card.brief == "Add CSV export."
    assert card.acceptance_criteria == ["returns 200", "rows filtered"]
    assert card.column_id == "backlog"
    assert cards.cards[card.id] == card
    assert len(audits.events) == 1
    event = audits.events[0]
    assert event.card_id == card.id
    assert event.event_type == "card.created"
    assert event.metadata["code"] == "KMD-1"


async def test_create_card_rejects_missing_project() -> None:
    use_case = CreateCardUseCase(
        FakeProjectRepository(),
        FakeCardRepository(),
        FakeAuditEventRepository(),
        _state_machine(),
    )

    with pytest.raises(ProjectNotFoundError):
        await use_case.execute(uuid4(), "Title", "Brief")


async def test_move_card_to_agent_column_enqueues_agent_and_audits() -> None:
    card = _card("backlog")
    cards = FakeCardRepository()
    cards.cards[card.id] = card
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = MoveCardUseCase(cards, audits, queue, _state_machine())

    saved = await use_case.execute(card.id, "coding")

    assert saved.column_id == "coding"
    assert cards.cards[card.id].column_id == "coding"
    assert queue.enqueued_agent_runs == [(card.id, "coder")]
    assert len(audits.events) == 1
    event = audits.events[0]
    assert event.event_type == "card.moved"
    assert event.metadata["from"] == "backlog"
    assert event.metadata["to"] == "coding"
    assert event.metadata["trigger_agent"] == "coder"


async def test_move_card_to_manual_column_does_not_enqueue_agent() -> None:
    card = _card("ready_to_approve")
    cards = FakeCardRepository()
    cards.cards[card.id] = card
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = MoveCardUseCase(cards, audits, queue, _state_machine())

    saved = await use_case.execute(card.id, "done")

    assert saved.column_id == "done"
    assert queue.enqueued_agent_runs == []
    assert audits.events[0].metadata["trigger_agent"] is None


@pytest.mark.parametrize(
    ("target_column", "expected_agent"),
    [
        ("backlog", None),
        ("coding", "coder"),
        ("qa_review", "qa"),
    ],
)
async def test_move_blocked_card_recovers_state_and_enqueues_target_agent(
    target_column: str,
    expected_agent: str | None,
) -> None:
    card = _card("blocked", is_blocked=True, retry_count=2)
    cards = FakeCardRepository()
    cards.cards[card.id] = card
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = MoveCardUseCase(cards, audits, queue, _state_machine())

    saved = await use_case.execute(card.id, target_column)

    assert saved.column_id == target_column
    assert saved.is_blocked is False
    assert saved.retry_count == 0
    assert cards.cards[card.id] == saved
    expected_enqueued = [(card.id, expected_agent)] if expected_agent is not None else []
    assert queue.enqueued_agent_runs == expected_enqueued
    assert len(audits.events) == 1
    event = audits.events[0]
    assert event.event_type == "card.moved"
    assert event.metadata["from"] == "blocked"
    assert event.metadata["to"] == target_column
    assert event.metadata["retry_count"] == 0
    assert event.metadata["is_blocked"] is False
    assert event.metadata["recovered"] is True
    assert event.metadata["trigger_agent"] == expected_agent


async def test_move_blocked_card_from_initial_column_is_rejected() -> None:
    card = _card("backlog", is_blocked=True, retry_count=2)
    cards = FakeCardRepository()
    cards.cards[card.id] = card
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = MoveCardUseCase(cards, audits, queue, _state_machine())

    with pytest.raises(CardBlockedError):
        await use_case.execute(card.id, "coding")

    assert card.column_id == "backlog"
    assert card.is_blocked is True
    assert card.retry_count == 2
    assert queue.enqueued_agent_runs == []
    assert audits.events == []


async def test_move_card_rejects_invalid_transition_without_side_effects() -> None:
    card = _card("backlog")
    cards = FakeCardRepository()
    cards.cards[card.id] = card
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = MoveCardUseCase(cards, audits, queue, _state_machine())

    with pytest.raises(InvalidTransitionError):
        await use_case.execute(card.id, "done")

    assert card.column_id == "backlog"
    assert audits.events == []
    assert queue.enqueued_agent_runs == []


async def test_move_card_rejects_missing_card() -> None:
    use_case = MoveCardUseCase(
        FakeCardRepository(),
        FakeAuditEventRepository(),
        FakeJobQueue(),
        _state_machine(),
    )

    with pytest.raises(CardNotFoundError):
        await use_case.execute(uuid4(), "coding")


@pytest.mark.parametrize(
    "status",
    [AgentRunStatus.PENDING, AgentRunStatus.RUNNING],
)
async def test_cancel_active_run_publishes_signal_and_audits(
    status: AgentRunStatus,
) -> None:
    run = AgentRun(
        id=uuid4(),
        card_id=uuid4(),
        role_id="coder",
        model_used="opencode/test",
        prompt_snapshot="prompt",
        status=status,
    )
    runs = FakeAgentRunRepository()
    runs.runs[run.id] = run
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = CancelRunUseCase(runs, audits, queue)

    result = await use_case.execute(run.id)

    assert result is run
    assert queue.cancelled_runs == [run.id]
    assert len(audits.events) == 1
    event = audits.events[0]
    assert event.card_id == run.card_id
    assert event.event_type == "run.cancel_requested"
    assert event.metadata["run_id"] == str(run.id)
    assert event.metadata["status"] == status.value


@pytest.mark.parametrize(
    "status",
    [AgentRunStatus.COMPLETED, AgentRunStatus.FAILED, AgentRunStatus.CANCELLED],
)
async def test_cancel_terminal_run_is_rejected(status: AgentRunStatus) -> None:
    run = AgentRun(
        id=uuid4(),
        card_id=uuid4(),
        role_id="qa",
        model_used="opencode/test",
        prompt_snapshot="prompt",
        status=status,
    )
    runs = FakeAgentRunRepository()
    runs.runs[run.id] = run
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = CancelRunUseCase(runs, audits, queue)

    with pytest.raises(RunNotCancellableError):
        await use_case.execute(run.id)

    assert queue.cancelled_runs == []
    assert audits.events == []


async def test_cancel_missing_run_is_rejected() -> None:
    use_case = CancelRunUseCase(
        FakeAgentRunRepository(),
        FakeAuditEventRepository(),
        FakeJobQueue(),
    )

    with pytest.raises(RunNotFoundError):
        await use_case.execute(uuid4())


@pytest.mark.parametrize(
    ("worktree_path", "branch_name", "expects_cleanup"),
    [
        ("/workspaces/demo/worktrees/kmd-1", "kumido/kmd-1", True),
        (None, None, False),
    ],
)
async def test_approve_card_moves_to_done_and_schedules_cleanup(
    worktree_path: str | None,
    branch_name: str | None,
    expects_cleanup: bool,
) -> None:
    card = _card(
        "ready_to_approve",
        worktree_path=worktree_path,
        branch_name=branch_name,
    )
    use_case, queue, audits, approver, _ = _approval_use_case(card)

    saved = await use_case.execute(card.id)

    assert saved.column_id == "done"
    assert len(audits.events) == 1
    event = audits.events[0]
    assert event.actor == "human"
    assert event.event_type == "card.approved"
    assert event.metadata["from"] == "ready_to_approve"
    assert event.metadata["to"] == "done"
    assert event.metadata["mode"] == "keep_branch"
    assert queue.cleanup_cards == ([card.id] if expects_cleanup else [])
    assert queue.cleanup_keep_branch == ([True] if expects_cleanup else [])
    assert approver.dirty_checks == []
    assert approver.merges == []


async def test_approve_card_merge_mode_checks_dirty_merges_and_deletes_branch() -> None:
    card = _card(
        "ready_to_approve",
        worktree_path="/workspaces/demo/worktrees/kmd-1",
        branch_name="kumido/kmd-1",
    )
    use_case, queue, audits, approver, _ = _approval_use_case(card)

    saved = await use_case.execute(card.id, mode=ApproveMode.MERGE)

    assert saved.column_id == "done"
    assert approver.dirty_checks == [("demo", "demo-app", "main")]
    assert approver.merges == [("demo", "demo-app", "kumido/kmd-1", "main")]
    assert queue.cleanup_cards == [card.id]
    assert queue.cleanup_keep_branch == [False]
    event = audits.events[0]
    assert event.event_type == "card.approved"
    assert event.metadata["mode"] == "merge"
    assert event.metadata["branch"] == "kumido/kmd-1"


async def test_approve_card_merge_mode_rejects_dirty_default_branch() -> None:
    card = _card(
        "ready_to_approve",
        worktree_path="/workspaces/demo/worktrees/kmd-1",
        branch_name="kumido/kmd-1",
    )
    use_case, queue, audits, approver, cards = _approval_use_case(card)
    approver.dirty = True

    with pytest.raises(WorkingTreeDirtyError):
        await use_case.execute(card.id, mode=ApproveMode.MERGE)

    assert card.column_id == "ready_to_approve"
    assert cards.cards[card.id].column_id == "ready_to_approve"
    assert approver.merges == []
    assert queue.cleanup_cards == []
    assert audits.events == []


@pytest.mark.parametrize(
    ("column_id", "is_blocked", "error_type"),
    [
        ("backlog", False, InvalidTransitionError),
        ("done", False, InvalidTransitionError),
        ("ready_to_approve", True, CardBlockedError),
    ],
)
async def test_approve_card_rejects_invalid_states(
    column_id: str,
    is_blocked: bool,
    error_type: type[Exception],
) -> None:
    card = _card(column_id, is_blocked=is_blocked)
    use_case, queue, audits, _, _ = _approval_use_case(card)

    with pytest.raises(error_type):
        await use_case.execute(card.id)

    assert audits.events == []
    assert queue.cleanup_cards == []
