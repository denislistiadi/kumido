"""Integration tests for PostgreSQL repositories and atomic card code allocation."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from src.application import ApprovePlanUseCase
from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card
from src.domain.entities.handoff_report import HandoffReport
from src.domain.entities.plan import Plan, PlanDraftCard, PlanStatus
from src.domain.entities.project import Project
from src.domain.errors import PlanStateError, ProjectNotFoundError
from src.domain.handoff import HandoffFinding, HandoffPayload, Verdict
from src.domain.state_machine import WorkflowStateMachine
from src.infrastructure.config_loader import YAMLConfigLoader
from src.infrastructure.db.repositories import (
    SqlAgentRunRepository,
    SqlAuditEventRepository,
    SqlCardRepository,
    SqlHandoffReportRepository,
    SqlPlanRepository,
    SqlProjectRepository,
)

ROOT = Path(__file__).resolve().parents[2]


async def _create_project(session: AsyncSession, slug: str = "kumido") -> Project:
    project = Project(
        id=uuid4(),
        name="Kumido",
        slug=slug,
        repo_url="git@github.com:example/kumido.git",
    )
    saved = await SqlProjectRepository(session).save(project)
    await session.commit()
    return saved


async def _create_card(session: AsyncSession, project: Project) -> Card:
    repository = SqlCardRepository(session)
    code = await repository.next_card_code(project.id)
    card = Card(
        id=uuid4(),
        project_id=project.id,
        code=code,
        title="Export report",
        brief="Add CSV export to the reporting endpoint.",
        column_id="backlog",
    )
    saved = await repository.save(card)
    await session.commit()
    return saved


async def _create_run(session: AsyncSession, card: Card, role_id: str = "coder") -> AgentRun:
    run = AgentRun(
        id=uuid4(),
        card_id=card.id,
        role_id=role_id,
        model_used="opencode/coder",
        prompt_snapshot="Implement the card.",
    )
    saved = await SqlAgentRunRepository(session).save(run)
    await session.commit()
    return saved


async def test_project_repository_crud(session: AsyncSession) -> None:
    repository = SqlProjectRepository(session)
    project = await _create_project(session)

    assert project.created_at is not None
    assert project.updated_at is not None
    assert project.card_prefix == "KMD"
    assert project.next_card_seq == 1
    assert project.default_branch == "main"
    assert project.workflow_name == "engineering"

    assert await repository.get_by_id(project.id) == project
    assert await repository.get_by_slug("kumido") == project
    assert await repository.get_by_id(uuid4()) is None
    assert await repository.get_by_slug("missing") is None

    project.name = "Kumido Renamed"
    project.card_prefix = "OPS"
    project.next_card_seq = 7
    project.default_branch = "develop"
    project.workflow_name = "research"
    updated = await repository.save(project)
    await session.commit()

    assert updated.name == "Kumido Renamed"
    assert updated.card_prefix == "OPS"
    assert updated.next_card_seq == 7
    assert updated.default_branch == "develop"
    assert updated.workflow_name == "research"
    assert updated.created_at == project.created_at

    assert await repository.list_all() == [updated]


async def test_database_defaults_match_specification(session: AsyncSession) -> None:
    project_id = uuid4()
    async with session.begin():
        project_row = (
            await session.execute(
                text(
                    "INSERT INTO projects (id, name, slug, repo_url) "
                    "VALUES (:id, :name, :slug, :repo_url) "
                    "RETURNING card_prefix, next_card_seq, default_branch, workflow_name"
                ),
                {
                    "id": project_id,
                    "name": "Defaults",
                    "slug": "defaults",
                    "repo_url": "git@example.com:defaults.git",
                },
            )
        ).one()

        card_row = (
            await session.execute(
                text(
                    "INSERT INTO cards (id, project_id, code, title, brief, column_id) "
                    "VALUES (:id, :project_id, :code, :title, :brief, :column_id) "
                    "RETURNING acceptance_criteria, retry_count, is_blocked"
                ),
                {
                    "id": uuid4(),
                    "project_id": project_id,
                    "code": "KMD-1",
                    "title": "Defaults",
                    "brief": "Check database defaults.",
                    "column_id": "backlog",
                },
            )
        ).one()

    assert tuple(project_row) == ("KMD", 1, "main", "engineering")
    assert tuple(card_row) == ([], 0, False)


async def test_card_repository_crud_and_code_allocation(session: AsyncSession) -> None:
    project = await _create_project(session)
    other_project = await _create_project(session, slug="other")
    repository = SqlCardRepository(session)

    card = await _create_card(session, project)
    assert card.code == "KMD-1"
    assert card.acceptance_criteria == []
    assert card.retry_count == 0
    assert card.is_blocked is False
    assert card.created_at is not None
    assert card.updated_at is not None

    card.column_id = "coding"
    card.acceptance_criteria = ["CSV endpoint returns 200", "Rows match the filter"]
    card.branch_name = "kumido/kmd-1"
    card.worktree_path = "/workspaces/kumido/worktrees/kmd-1"
    card.retry_count = 1
    card.is_blocked = True
    updated = await repository.save(card)
    await session.commit()

    assert updated.column_id == "coding"
    assert updated.acceptance_criteria == [
        "CSV endpoint returns 200",
        "Rows match the filter",
    ]
    assert updated.branch_name == "kumido/kmd-1"
    assert updated.worktree_path == "/workspaces/kumido/worktrees/kmd-1"
    assert updated.retry_count == 1
    assert updated.is_blocked is True
    assert await repository.get_by_id(card.id) == updated

    second_card = await _create_card(session, project)
    other_card = await _create_card(session, other_project)
    assert second_card.code == "KMD-2"
    assert other_card.code == "KMD-1"

    assert [item.code for item in await repository.list_by_project(project.id)] == [
        "KMD-1",
        "KMD-2",
    ]
    assert [item.id for item in await repository.list_by_project(other_project.id)] == [
        other_card.id
    ]

    duplicate = Card(
        id=uuid4(),
        project_id=project.id,
        code=card.code,
        title="Duplicate",
        brief="Reuse an existing code.",
        column_id="backlog",
    )
    with pytest.raises(IntegrityError):
        await repository.save(duplicate)
    await session.rollback()

    with pytest.raises(ProjectNotFoundError):
        await repository.next_card_code(uuid4())
    await session.rollback()


async def test_agent_run_history_round_trip(session: AsyncSession) -> None:
    project = await _create_project(session)
    card = await _create_card(session, project)
    repository = SqlAgentRunRepository(session)

    first = await _create_run(session, card)
    second = await _create_run(session, card, role_id="qa")
    third = await _create_run(session, card)

    assert first.status is AgentRunStatus.PENDING
    assert first.log_text == ""
    assert first.exit_code is None
    assert first.created_at is not None

    first.status = AgentRunStatus.RUNNING
    first.started_at = datetime.now(UTC)
    await repository.save(first)
    await session.commit()

    first.status = AgentRunStatus.COMPLETED
    first.finished_at = datetime.now(UTC)
    first.exit_code = 0
    first.commit_sha = "a" * 40
    first.log_text = "implemented export endpoint"
    completed = await repository.save(first)
    await session.commit()

    assert completed.status is AgentRunStatus.COMPLETED
    assert completed.exit_code == 0
    assert completed.commit_sha == "a" * 40
    assert completed.log_text == "implemented export endpoint"
    assert completed.started_at is not None
    assert completed.finished_at is not None
    assert await repository.get_by_id(first.id) == completed

    history = await repository.list_by_card(card.id)
    assert len(history) == 3
    assert {run.id for run in history} == {first.id, second.id, third.id}
    statuses = {run.id: run.status for run in history}
    assert statuses[first.id] is AgentRunStatus.COMPLETED
    assert statuses[second.id] is AgentRunStatus.PENDING
    assert statuses[third.id] is AgentRunStatus.PENDING


async def test_handoff_report_round_trip_and_unique_run(session: AsyncSession) -> None:
    project = await _create_project(session)
    card = await _create_card(session, project)
    run = await _create_run(session, card, role_id="qa")
    repository = SqlHandoffReportRepository(session)

    payload = HandoffPayload(
        role="qa",
        verdict=Verdict.FAIL,
        summary="Export endpoint breaks on empty datasets.",
        changed_files=["src/api/export.py"],
        commands_run=["pytest tests/test_export.py"],
        findings=[
            HandoffFinding(
                file="src/api/export.py",
                line=42,
                severity="high",
                message="Division by zero on an empty dataset.",
            )
        ],
        artifacts=[],
    )
    report = HandoffReport(
        id=uuid4(),
        run_id=run.id,
        card_id=card.id,
        role_id="qa",
        verdict=Verdict.FAIL,
        payload=payload,
    )
    saved = await repository.save(report)
    await session.commit()

    assert saved.created_at is not None
    fetched = await repository.get_by_run_id(run.id)
    assert fetched == saved
    assert fetched is not None
    assert fetched.payload == payload
    assert fetched.verdict is Verdict.FAIL
    assert [item.id for item in await repository.list_by_card(card.id)] == [saved.id]
    assert await repository.get_by_run_id(uuid4()) is None

    duplicate = HandoffReport(
        id=uuid4(),
        run_id=run.id,
        card_id=card.id,
        role_id="qa",
        verdict=Verdict.PASS,
        payload=HandoffPayload(role="qa", verdict=Verdict.PASS, summary="Duplicate."),
    )
    with pytest.raises(IntegrityError):
        await repository.save(duplicate)
    await session.rollback()


async def test_audit_event_record_and_card_history(session: AsyncSession) -> None:
    project = await _create_project(session)
    card = await _create_card(session, project)
    repository = SqlAuditEventRepository(session)

    event = AuditEvent(
        id=uuid4(),
        card_id=card.id,
        actor="agent:qa",
        event_type="card.moved",
        metadata={"from": "coding", "to": "qa_review", "retry": 0},
    )
    saved = await repository.record(event)
    await session.commit()

    assert saved.created_at is not None
    assert saved.metadata == {"from": "coding", "to": "qa_review", "retry": 0}

    system_event = AuditEvent(
        id=uuid4(),
        card_id=None,
        actor="system",
        event_type="worker.started",
    )
    await repository.record(system_event)
    await session.commit()

    second_card_event = AuditEvent(
        id=uuid4(),
        card_id=card.id,
        actor="human",
        event_type="card.approved",
        metadata={"merge_commit": "b" * 40},
    )
    await repository.record(second_card_event)
    await session.commit()

    history = await repository.list_by_card(card.id)
    assert len(history) == 2
    assert {item.id for item in history} == {saved.id, second_card_event.id}
    assert all(item.metadata for item in history)


async def test_concurrent_card_code_allocation_is_unique(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    project = await _create_project(session)

    async def allocate(index: int) -> str:
        async with session_factory() as worker_session:
            repository = SqlCardRepository(worker_session)
            async with worker_session.begin():
                code = await repository.next_card_code(project.id)
                card = Card(
                    id=uuid4(),
                    project_id=project.id,
                    code=code,
                    title=f"Concurrent card {index}",
                    brief="Allocated concurrently.",
                    column_id="backlog",
                )
                await repository.save(card)
            return code

    codes = await asyncio.gather(*(allocate(index) for index in range(8)))
    expected = [f"KMD-{sequence}" for sequence in range(1, 9)]
    assert sorted(codes, key=lambda code: int(code.split("-")[1])) == expected
    assert len(set(codes)) == 8

    async with session_factory() as verification_session:
        stored_project = await SqlProjectRepository(verification_session).get_by_id(project.id)
        stored_cards = await SqlCardRepository(verification_session).list_by_project(project.id)

    assert stored_project is not None
    assert stored_project.next_card_seq == 9
    assert len(stored_cards) == 8
    assert {card.code for card in stored_cards} == set(expected)


async def test_plan_repository_round_trip_card_provenance_and_listing(
    session: AsyncSession,
) -> None:
    project = await _create_project(session)
    other_project = await _create_project(session, slug="other")
    plans = SqlPlanRepository(session)
    first_draft_id = uuid4()
    plan = await plans.save(
        Plan(
            id=uuid4(),
            project_id=project.id,
            prompt="Add CSV export to the reporting endpoint.",
        )
    )
    await session.commit()
    assert plan.status is PlanStatus.DRAFTING
    assert plan.summary == ""
    assert plan.draft_cards == []
    assert plan.revision_count == 0
    assert plan.feedback_history == []
    assert plan.log_text == ""
    assert plan.error_message is None
    assert plan.created_at is not None
    assert plan.updated_at is not None

    plan.status = PlanStatus.READY_FOR_REVIEW
    plan.summary = "Use a CSV serializer and update the export route."
    plan.draft_cards = [
        PlanDraftCard(
            id=first_draft_id,
            title="Render CSV",
            brief="Write report rows as CSV.",
            acceptance_criteria=["Header row present"],
            target_files=["src/export.py"],
            selected=True,
            order=1,
        ),
        PlanDraftCard(
            id=uuid4(),
            title="Skip task",
            brief="Not selected.",
            selected=False,
            order=2,
        ),
    ]
    plan.revision_count = 1
    plan.feedback_history = ["Split API and UI work."]
    plan.log_text = "read files\nvalidated plan\n"
    updated = await plans.save(plan)
    await session.commit()

    loaded = await plans.get_by_id(plan.id)
    assert loaded is not None
    assert loaded.status is PlanStatus.READY_FOR_REVIEW
    assert loaded.summary == "Use a CSV serializer and update the export route."
    assert [draft.id for draft in loaded.draft_cards] == [
        first_draft_id,
        loaded.draft_cards[1].id,
    ]
    assert loaded.draft_cards[0].title == "Render CSV"
    assert loaded.draft_cards[0].acceptance_criteria == ["Header row present"]
    assert loaded.draft_cards[0].target_files == ["src/export.py"]
    assert loaded.draft_cards[0].selected is True
    assert loaded.draft_cards[1].selected is False
    assert loaded.revision_count == 1
    assert loaded.feedback_history == ["Split API and UI work."]
    assert loaded.log_text == "read files\nvalidated plan\n"
    assert updated.updated_at is not None

    failed = await plans.save(
        Plan(
            id=uuid4(),
            project_id=project.id,
            prompt="Retryable plan.",
            status=PlanStatus.FAILED,
            error_message="Planner timed out",
        )
    )
    foreign = await plans.save(
        Plan(
            id=uuid4(),
            project_id=other_project.id,
            prompt="Other project plan.",
        )
    )
    await session.commit()

    listed = await plans.list_by_project(project.id)
    assert {item.id for item in listed} == {plan.id, failed.id}
    assert foreign.id not in {item.id for item in listed}
    assert [item.id for item in listed] == [
        item.id
        for item in sorted(
            listed,
            key=lambda item: (item.created_at, item.id),
            reverse=True,
        )
    ]

    cards = SqlCardRepository(session)
    card = await cards.save(
        Card(
            id=uuid4(),
            project_id=project.id,
            code="KMD-1",
            title="Render CSV",
            brief="Write report rows as CSV.",
            acceptance_criteria=["Header row present"],
            column_id="backlog",
            plan_id=plan.id,
        )
    )
    await session.commit()
    reloaded_card = await cards.get_by_id(card.id)
    assert reloaded_card is not None
    assert reloaded_card.plan_id == plan.id

    await session.execute(
        text("DELETE FROM plans WHERE id = :plan_id"),
        {"plan_id": plan.id},
    )
    await session.commit()
    session.expire_all()
    orphaned_card = await cards.get_by_id(card.id)
    assert orphaned_card is not None
    assert orphaned_card.plan_id is None


async def test_concurrent_plan_approval_creates_cards_once(
    session: AsyncSession,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    project = await _create_project(session)
    plan = await SqlPlanRepository(session).save(
        Plan(
            id=uuid4(),
            project_id=project.id,
            prompt="Add CSV export.",
            status=PlanStatus.READY_FOR_REVIEW,
            summary="Create two backlog cards.",
            draft_cards=[
                PlanDraftCard(
                    id=uuid4(),
                    title="First task",
                    brief="First brief.",
                    order=1,
                ),
                PlanDraftCard(
                    id=uuid4(),
                    title="Second task",
                    brief="Second brief.",
                    order=2,
                ),
            ],
        )
    )
    await session.commit()
    workflow = YAMLConfigLoader(ROOT / "configs").load_workflow(project.workflow_name)
    machine = WorkflowStateMachine(workflow)

    async def approve() -> str:
        async with session_factory() as worker_session:
            projects = SqlProjectRepository(worker_session)
            plans = SqlPlanRepository(worker_session)
            loaded_project = await projects.get_by_id(project.id)
            assert loaded_project is not None
            loaded_plan = await plans.get_by_id(plan.id)
            assert loaded_plan is not None
            use_case = ApprovePlanUseCase(
                plans,
                SqlCardRepository(worker_session),
                SqlAuditEventRepository(worker_session),
                machine,
            )
            try:
                await use_case.execute(loaded_plan.id, loaded_project)
                await worker_session.commit()
                return "approved"
            except PlanStateError:
                await worker_session.rollback()
                return "conflict"

    outcomes = await asyncio.gather(approve(), approve())
    assert sorted(outcomes) == ["approved", "conflict"]

    async with session_factory() as verification_session:
        stored_plan = await SqlPlanRepository(verification_session).get_by_id(plan.id)
        stored_project = await SqlProjectRepository(verification_session).get_by_id(
            project.id
        )
        stored_cards = await SqlCardRepository(verification_session).list_by_project(
            project.id
        )

    assert stored_plan is not None
    assert stored_plan.status is PlanStatus.APPROVED
    assert stored_project is not None
    assert stored_project.next_card_seq == 3
    assert [card.code for card in stored_cards] == ["KMD-1", "KMD-2"]
    assert [card.title for card in stored_cards] == ["First task", "Second task"]
    assert all(card.plan_id == plan.id for card in stored_cards)
