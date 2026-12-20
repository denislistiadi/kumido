"""Tests for pure domain entities and card code formatting."""

from uuid import uuid4

import pytest

from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.audit_event import AuditEvent
from src.domain.entities.card import Card, format_card_code
from src.domain.entities.handoff_report import HandoffReport
from src.domain.entities.project import DEFAULT_CARD_PREFIX, Project
from src.domain.handoff import HandoffPayload, Verdict


def test_project_defaults_match_specification() -> None:
    project = Project(
        id=uuid4(),
        name="Kumido",
        slug="kumido",
        repo_url="git@github.com:example/kumido.git",
    )

    assert DEFAULT_CARD_PREFIX == "KMD"
    assert project.card_prefix == "KMD"
    assert project.next_card_seq == 1
    assert project.default_branch == "main"
    assert project.workflow_name == "engineering"


def test_format_card_code_builds_prefixed_uppercase_code() -> None:
    assert format_card_code("KMD", 1) == "KMD-1"
    assert format_card_code(" kmd ", 12) == "KMD-12"


@pytest.mark.parametrize("prefix", ["", "   "])
def test_format_card_code_rejects_blank_prefix(prefix: str) -> None:
    with pytest.raises(ValueError, match="prefix"):
        format_card_code(prefix, 1)


def test_format_card_code_rejects_non_positive_sequence() -> None:
    with pytest.raises(ValueError, match="sequence"):
        format_card_code("KMD", 0)


def test_card_defaults_match_specification() -> None:
    card = Card(
        id=uuid4(),
        project_id=uuid4(),
        code=format_card_code("KMD", 12),
        title="Export report",
        brief="Add CSV export.",
        column_id="backlog",
    )

    assert card.code == "KMD-12"
    assert card.acceptance_criteria == []
    assert card.branch_name is None
    assert card.worktree_path is None
    assert card.retry_count == 0
    assert card.is_blocked is False
    assert card.created_at is None
    assert card.updated_at is None


def test_agent_run_defaults_to_pending_status() -> None:
    run = AgentRun(
        id=uuid4(),
        card_id=uuid4(),
        role_id="coder",
        model_used="opencode/coder",
        prompt_snapshot="Implement the card.",
    )

    assert run.status is AgentRunStatus.PENDING
    assert run.log_text == ""
    assert run.exit_code is None
    assert run.commit_sha is None
    assert {status.value for status in AgentRunStatus} == {
        "PENDING",
        "RUNNING",
        "COMPLETED",
        "FAILED",
        "CANCELLED",
    }


def test_handoff_report_holds_validated_payload() -> None:
    payload = HandoffPayload(role="qa", verdict=Verdict.PASS, summary="Looks good.")
    report = HandoffReport(
        id=uuid4(),
        run_id=uuid4(),
        card_id=uuid4(),
        role_id="qa",
        verdict=Verdict.PASS,
        payload=payload,
    )

    assert report.payload is payload
    assert report.verdict is Verdict.PASS


def test_audit_event_defaults_to_empty_metadata() -> None:
    event = AuditEvent(
        id=uuid4(),
        card_id=None,
        actor="system",
        event_type="worker.started",
    )

    assert event.metadata == {}
