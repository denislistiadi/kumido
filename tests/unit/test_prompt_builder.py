"""Unit tests for the worker agent prompt builder."""

from datetime import UTC, datetime
from uuid import uuid4

from src.domain.agents import AgentRoleDefinition
from src.domain.entities.card import Card
from src.domain.entities.handoff_report import HandoffReport
from src.domain.handoff import HandoffFinding, HandoffPayload, Verdict
from src.infrastructure.queue.prompt_builder import AgentPromptBuilder


def _role() -> AgentRoleDefinition:
    return AgentRoleDefinition(
        id="coder",
        model="opencode/test-coder",
        timeout_seconds=900,
        instructions="Implement the brief inside the worktree and never merge.",
    )


def _card() -> Card:
    return Card(
        id=uuid4(),
        project_id=uuid4(),
        code="KMD-7",
        title="Export report",
        brief="Add CSV export to the reporting endpoint.",
        column_id="coding",
        acceptance_criteria=["Endpoint returns 200", "Rows match the filter"],
        retry_count=1,
    )


def test_prompt_includes_card_context_role_and_handoff_contract() -> None:
    prompt = AgentPromptBuilder().build(
        card=_card(),
        role=_role(),
        previous_handoffs=[],
    )

    assert "Implement the brief inside the worktree and never merge." in prompt
    assert "KMD-7: Export report" in prompt
    assert "Add CSV export to the reporting endpoint." in prompt
    assert "- Endpoint returns 200" in prompt
    assert "- Rows match the filter" in prompt
    assert "Current retry count: 1" in prompt
    assert "No previous handoffs for this card." in prompt
    assert ".kumido/handoff.json" in prompt
    assert 'Set `role` to "coder"' in prompt
    assert "NEEDS_HUMAN" in prompt
    assert "changed_files" in prompt
    assert "findings" in prompt


def test_prompt_injects_previous_qa_findings_for_revisions() -> None:
    qa_payload = HandoffPayload(
        role="qa",
        verdict=Verdict.FAIL,
        summary="Export route crashes on an empty dataset.",
        changed_files=["src/api/export.py"],
        commands_run=["pytest tests/test_export.py"],
        findings=[
            HandoffFinding(
                file="src/api/export.py",
                line=42,
                severity="high",
                message="Division by zero when the dataset is empty.",
            )
        ],
        artifacts=[],
    )
    previous = HandoffReport(
        id=uuid4(),
        run_id=uuid4(),
        card_id=uuid4(),
        role_id="qa",
        verdict=Verdict.FAIL,
        payload=qa_payload,
        created_at=datetime.now(UTC),
    )

    prompt = AgentPromptBuilder().build(
        card=_card(),
        role=_role(),
        previous_handoffs=[previous],
    )

    assert "### qa — FAIL" in prompt
    assert "Export route crashes on an empty dataset." in prompt
    assert "[high] src/api/export.py:42 — Division by zero when the dataset is empty." in prompt
    assert "pytest tests/test_export.py" in prompt
