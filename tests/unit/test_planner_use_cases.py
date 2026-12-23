"""Unit tests for AI planner application use cases and fake ports."""

from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from src.application import (
    ApprovePlanUseCase,
    CreatePlanUseCase,
    DiscardPlanUseCase,
    RevisePlanUseCase,
    UpdatePlanDraftUseCase,
)
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.entities.plan import Plan, PlanDraftCard, PlanStatus
from src.domain.entities.project import Project
from src.domain.errors import (
    InvalidInputError,
    PlanNotFoundError,
    PlanSelectionError,
    PlanStateError,
    ProjectNotFoundError,
)
from src.domain.state_machine import WorkflowStateMachine
from src.infrastructure.config_loader import YAMLConfigLoader

CONFIGS_DIR = Path(__file__).resolve().parents[2] / "configs"


class FakeProjectRepository:
    def __init__(self) -> None:
        self.projects: dict[UUID, Project] = {}

    async def get_by_id(self, project_id: UUID) -> Project | None:
        return self.projects.get(project_id)

    async def save(self, project: Project) -> Project:
        self.projects[project.id] = project
        return project


class FakePlanRepository:
    def __init__(self) -> None:
        self.plans: dict[UUID, Plan] = {}

    async def get_by_id(self, plan_id: UUID) -> Plan | None:
        return self.plans.get(plan_id)

    async def get_for_update(self, plan_id: UUID) -> Plan | None:
        return self.plans.get(plan_id)

    async def save(self, plan: Plan) -> Plan:
        self.plans[plan.id] = plan
        return plan

    async def list_by_project(self, project_id: UUID) -> list[Plan]:
        return [plan for plan in self.plans.values() if plan.project_id == project_id]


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
        cards = [card for card in self.cards.values() if card.project_id == project_id]
        return sorted(
            cards,
            key=lambda card: (card.created_at or datetime.min.replace(tzinfo=UTC), card.id),
        )


class FakeAuditEventRepository:
    def __init__(self) -> None:
        self.events: list[AuditEvent] = []

    async def record(self, event: AuditEvent) -> AuditEvent:
        self.events.append(event)
        return event


class FakeJobQueue:
    def __init__(self) -> None:
        self.enqueued_plans: list[UUID] = []

    async def enqueue_planner_run(self, plan_id: UUID) -> None:
        self.enqueued_plans.append(plan_id)


def _state_machine() -> WorkflowStateMachine:
    workflow = YAMLConfigLoader(CONFIGS_DIR).load_workflow("engineering")
    return WorkflowStateMachine(workflow)


def _project() -> Project:
    return Project(
        id=uuid4(),
        name="Demo",
        slug="demo",
        repo_url="demo-app",
    )


def _draft(
    title: str = "Task",
    brief: str = "Do the task.",
    *,
    order: int = 1,
    selected: bool = True,
    criteria: list[str] | None = None,
    target_files: list[str] | None = None,
) -> PlanDraftCard:
    return PlanDraftCard(
        id=uuid4(),
        title=title,
        brief=brief,
        acceptance_criteria=list(criteria or []),
        target_files=list(target_files or []),
        selected=selected,
        order=order,
    )


def _plan(
    status: PlanStatus = PlanStatus.READY_FOR_REVIEW,
    **overrides: object,
) -> Plan:
    values: dict[str, object] = {
        "id": uuid4(),
        "project_id": uuid4(),
        "prompt": "Add CSV export.",
        "status": status,
    }
    values.update(overrides)
    return Plan(**values)  # type: ignore[arg-type]


async def test_create_plan_saves_drafting_plan_records_audit_and_enqueues() -> None:
    project = _project()
    projects = FakeProjectRepository()
    projects.projects[project.id] = project
    plans = FakePlanRepository()
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()

    plan = await CreatePlanUseCase(projects, plans, audits, queue).execute(
        project.id,
        "  Add CSV export  ",
    )

    assert plan.status is PlanStatus.DRAFTING
    assert plan.prompt == "Add CSV export"
    assert plan.project_id == project.id
    assert plans.plans[plan.id] is plan
    assert queue.enqueued_plans == [plan.id]
    assert len(audits.events) == 1
    event = audits.events[0]
    assert event.actor == "human"
    assert event.event_type == "plan.created"
    assert event.card_id is None
    assert event.metadata["plan_id"] == str(plan.id)
    assert event.metadata["project_id"] == str(project.id)


async def test_create_plan_can_defer_enqueue_and_rejects_invalid_input() -> None:
    project = _project()
    projects = FakeProjectRepository()
    projects.projects[project.id] = project
    plans = FakePlanRepository()
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = CreatePlanUseCase(projects, plans, audits, queue)

    plan = await use_case.execute(project.id, "Add CSV export", enqueue=False)
    assert queue.enqueued_plans == []
    assert plans.plans[plan.id] is plan

    with pytest.raises(InvalidInputError):
        await use_case.execute(project.id, "  ")
    with pytest.raises(ProjectNotFoundError):
        await use_case.execute(uuid4(), "Add CSV export")


async def test_update_plan_draft_normalizes_cards_and_requires_review_status() -> None:
    plan = _plan()
    plans = FakePlanRepository()
    plans.plans[plan.id] = plan
    audits = FakeAuditEventRepository()
    first_id = uuid4()
    second_id = uuid4()
    drafts = [
        PlanDraftCard(
            id=first_id,
            title="  Render CSV  ",
            brief="  Write rows.  ",
            acceptance_criteria=[" Header present ", " "],
            target_files=[" src/export.py ", ""],
            selected=False,
            order=9,
        ),
        PlanDraftCard(
            id=second_id,
            title="Add route",
            brief="Expose the endpoint.",
            acceptance_criteria=["Returns 200"],
            target_files=["src/api.py"],
            selected=True,
            order=4,
        ),
    ]

    saved = await UpdatePlanDraftUseCase(plans, audits).execute(plan.id, drafts)

    assert [card.id for card in saved.draft_cards] == [first_id, second_id]
    assert [card.order for card in saved.draft_cards] == [1, 2]
    assert saved.draft_cards[0].title == "Render CSV"
    assert saved.draft_cards[0].brief == "Write rows."
    assert saved.draft_cards[0].acceptance_criteria == ["Header present"]
    assert saved.draft_cards[0].target_files == ["src/export.py"]
    assert [card.selected for card in saved.draft_cards] == [False, True]
    assert len(audits.events) == 1
    event = audits.events[0]
    assert event.event_type == "plan.updated"
    assert event.metadata == {
        "plan_id": str(plan.id),
        "draft_count": 2,
        "selected_count": 1,
    }


async def test_update_plan_draft_rejects_wrong_status_blank_fields_and_duplicates() -> None:
    drafts = FakePlanRepository()
    audits = FakeAuditEventRepository()
    use_case = UpdatePlanDraftUseCase(drafts, audits)

    drafting = _plan(status=PlanStatus.DRAFTING)
    drafts.plans[drafting.id] = drafting
    with pytest.raises(PlanStateError):
        await use_case.execute(drafting.id, [])

    review = _plan()
    drafts.plans[review.id] = review
    shared_id = uuid4()
    duplicate = [
        PlanDraftCard(id=shared_id, title="A", brief="B"),
        PlanDraftCard(id=shared_id, title="C", brief="D"),
    ]
    with pytest.raises(InvalidInputError, match="Duplicate"):
        await use_case.execute(review.id, duplicate)

    blank = [PlanDraftCard(id=uuid4(), title=" ", brief="B")]
    with pytest.raises(InvalidInputError, match="title"):
        await use_case.execute(review.id, blank)
    assert review.draft_cards == []
    assert audits.events == []

    with pytest.raises(PlanNotFoundError):
        await use_case.execute(uuid4(), [])


async def test_revise_plan_with_feedback_resets_state_and_enqueues() -> None:
    plan = _plan(
        summary="Old summary",
        draft_cards=[_draft()],
        revision_count=0,
        error_message="old error",
        log_text="old log",
    )
    plans = FakePlanRepository()
    plans.plans[plan.id] = plan
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()

    saved = await RevisePlanUseCase(plans, audits, queue).execute(
        plan.id,
        "  Split the API and UI tasks.  ",
    )

    assert saved.status is PlanStatus.DRAFTING
    assert saved.revision_count == 1
    assert saved.feedback_history == ["Split the API and UI tasks."]
    assert saved.error_message is None
    assert saved.log_text == ""
    assert queue.enqueued_plans == [plan.id]
    event = audits.events[0]
    assert event.event_type == "plan.revised"
    assert event.metadata == {
        "plan_id": str(plan.id),
        "revision_count": 1,
        "retry": False,
    }


async def test_revise_plan_retries_failed_plan_and_rejects_invalid_states() -> None:
    plans = FakePlanRepository()
    audits = FakeAuditEventRepository()
    queue = FakeJobQueue()
    use_case = RevisePlanUseCase(plans, audits, queue)

    failed = _plan(status=PlanStatus.FAILED, error_message="timeout", revision_count=1)
    plans.plans[failed.id] = failed
    retried = await use_case.execute(failed.id)
    assert retried.status is PlanStatus.DRAFTING
    assert retried.revision_count == 2
    assert retried.error_message is None
    assert retried.feedback_history == []
    assert queue.enqueued_plans == [failed.id]
    assert audits.events[0].metadata["retry"] is True

    review = _plan()
    plans.plans[review.id] = review
    with pytest.raises(InvalidInputError, match="feedback"):
        await use_case.execute(review.id, "   ")

    drafting = _plan(status=PlanStatus.DRAFTING)
    plans.plans[drafting.id] = drafting
    with pytest.raises(PlanStateError):
        await use_case.execute(drafting.id)

    with pytest.raises(PlanNotFoundError):
        await use_case.execute(uuid4())


async def test_approve_plan_creates_selected_cards_in_order_with_plan_provenance() -> None:
    project = _project()
    plan = _plan(
        draft_cards=[
            _draft(
                "Second task",
                "Second brief.",
                order=2,
                selected=True,
                criteria=[" Second criterion ", ""],
                target_files=[" src/second.py "],
            ),
            _draft("Skipped task", "Skipped brief.", order=3, selected=False),
            _draft(
                "First task",
                "First brief.",
                order=1,
                selected=True,
                criteria=["First criterion"],
                target_files=["src/first.py"],
            ),
        ]
    )
    plans = FakePlanRepository()
    plans.plans[plan.id] = plan
    cards = FakeCardRepository()
    audits = FakeAuditEventRepository()
    use_case = ApprovePlanUseCase(plans, cards, audits, _state_machine())

    created = await use_case.execute(plan.id, project)

    assert [card.code for card in created] == ["KMD-1", "KMD-2"]
    assert [card.title for card in created] == ["First task", "Second task"]
    assert [card.brief for card in created] == ["First brief.", "Second brief."]
    assert [card.acceptance_criteria for card in created] == [
        ["First criterion"],
        ["Second criterion"],
    ]
    assert all(card.project_id == project.id for card in created)
    assert all(card.column_id == "backlog" for card in created)
    assert all(card.plan_id == plan.id for card in created)
    assert created[0].created_at is not None
    assert created[1].created_at is not None
    assert created[0].created_at < created[1].created_at
    assert [card.code for card in await cards.list_by_project(project.id)] == [
        "KMD-1",
        "KMD-2",
    ]
    assert plan.status is PlanStatus.APPROVED
    assert len(audits.events) == 3
    assert [event.event_type for event in audits.events] == [
        "card.created",
        "card.created",
        "plan.approved",
    ]
    assert all(event.metadata["source"] == "ai_planner" for event in audits.events[:2])
    approved = audits.events[-1]
    assert approved.actor == "human"
    assert approved.metadata["plan_id"] == str(plan.id)
    assert approved.metadata["card_codes"] == ["KMD-1", "KMD-2"]
    assert approved.metadata["count"] == 2


async def test_approve_plan_rejects_resubmission_selection_and_blank_tasks() -> None:
    project = _project()
    plans = FakePlanRepository()
    cards = FakeCardRepository()
    audits = FakeAuditEventRepository()
    use_case = ApprovePlanUseCase(plans, cards, audits, _state_machine())

    plan = _plan(draft_cards=[_draft("Task", "Brief.", order=1)])
    plans.plans[plan.id] = plan

    created = await use_case.execute(plan.id, project)
    assert len(created) == 1
    assert len(cards.allocated_codes) == 1

    with pytest.raises(PlanStateError):
        await use_case.execute(plan.id, project)
    assert len(cards.allocated_codes) == 1

    no_selection = _plan(draft_cards=[_draft("Task", "Brief.", selected=False)])
    plans.plans[no_selection.id] = no_selection
    with pytest.raises(PlanSelectionError):
        await use_case.execute(no_selection.id, project)
    assert no_selection.status is PlanStatus.READY_FOR_REVIEW

    blank = _plan(
        draft_cards=[
            _draft("Valid", "Brief.", order=1),
            _draft("   ", "Missing title.", order=2),
        ]
    )
    plans.plans[blank.id] = blank
    allocated_before = len(cards.allocated_codes)
    with pytest.raises(InvalidInputError):
        await use_case.execute(blank.id, project)
    assert len(cards.allocated_codes) == allocated_before
    assert blank.status is PlanStatus.READY_FOR_REVIEW

    with pytest.raises(PlanNotFoundError):
        await use_case.execute(uuid4(), project)


@pytest.mark.parametrize("status", [PlanStatus.READY_FOR_REVIEW, PlanStatus.FAILED])
async def test_discard_plan_marks_reviewable_or_failed_plan_discarded(
    status: PlanStatus,
) -> None:
    plan = _plan(status=status)
    plans = FakePlanRepository()
    plans.plans[plan.id] = plan
    audits = FakeAuditEventRepository()

    saved = await DiscardPlanUseCase(plans, audits).execute(plan.id)

    assert saved.status is PlanStatus.DISCARDED
    assert len(audits.events) == 1
    assert audits.events[0].event_type == "plan.discarded"
    assert audits.events[0].metadata == {"plan_id": str(plan.id)}


async def test_discard_plan_is_idempotent_and_rejects_protected_states() -> None:
    plans = FakePlanRepository()
    audits = FakeAuditEventRepository()
    use_case = DiscardPlanUseCase(plans, audits)

    discarded = _plan(status=PlanStatus.DISCARDED)
    plans.plans[discarded.id] = discarded
    assert await use_case.execute(discarded.id) is discarded
    assert audits.events == []

    for status in (PlanStatus.APPROVED, PlanStatus.DRAFTING):
        protected = _plan(status=status)
        plans.plans[protected.id] = protected
        with pytest.raises(PlanStateError):
            await use_case.execute(protected.id)
        assert protected.status is status

    with pytest.raises(PlanNotFoundError):
        await use_case.execute(uuid4())
