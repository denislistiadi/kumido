"""Unit tests for the config-driven workflow state machine."""

from pathlib import Path
from uuid import uuid4

import pytest

from src.domain.entities.card import Card
from src.domain.errors import CardBlockedError, InvalidTransitionError
from src.domain.state_machine import AgentOutcome, TransitionDecision, WorkflowStateMachine
from src.infrastructure.config_loader import YAMLConfigLoader

CONFIGS_DIR = Path(__file__).resolve().parents[2] / "configs"


def _machine() -> WorkflowStateMachine:
    workflow = YAMLConfigLoader(CONFIGS_DIR).load_workflow("engineering")
    return WorkflowStateMachine(workflow)


def _card(
    column_id: str = "backlog",
    *,
    retry_count: int = 0,
    is_blocked: bool = False,
) -> Card:
    return Card(
        id=uuid4(),
        project_id=uuid4(),
        code="KMD-12",
        title="Export report",
        brief="Add CSV export.",
        column_id=column_id,
        retry_count=retry_count,
        is_blocked=is_blocked,
    )


def test_manual_transition_to_agent_column_triggers_target_agent() -> None:
    machine = _machine()
    card = _card("backlog")

    decision = machine.transition(card, "coding")

    assert decision == TransitionDecision(next_column="coding", trigger_agent="coder")
    assert card.column_id == "backlog"
    decision.apply_to(card)
    assert card.column_id == "coding"
    assert card.retry_count == 0
    assert card.is_blocked is False


def test_manual_transition_to_done_has_no_trigger_agent() -> None:
    machine = _machine()
    card = _card("ready_to_approve")

    decision = machine.transition(card, "done")

    assert decision.next_column == "done"
    assert decision.trigger_agent is None
    decision.apply_to(card)
    assert card.column_id == "done"


@pytest.mark.parametrize(
    ("column_id", "target_column"),
    [
        ("backlog", "done"),
        ("ready_to_approve", "coding"),
        ("coding", "qa_review"),
    ],
)
def test_invalid_manual_transitions_are_rejected(
    column_id: str,
    target_column: str,
) -> None:
    machine = _machine()

    with pytest.raises(InvalidTransitionError):
        machine.transition(_card(column_id), target_column)


def test_terminal_column_has_no_outgoing_manual_transition() -> None:
    machine = _machine()

    with pytest.raises(InvalidTransitionError):
        machine.transition(_card("done"), "backlog")


@pytest.mark.parametrize(
    ("target_column", "trigger_agent"),
    [
        ("backlog", None),
        ("coding", "coder"),
        ("qa_review", "qa"),
    ],
)
def test_blocked_card_can_be_recovered_from_blocked_column(
    target_column: str,
    trigger_agent: str | None,
) -> None:
    machine = _machine()
    card = _card("blocked", retry_count=2, is_blocked=True)

    decision = machine.transition(card, target_column)

    assert decision.next_column == target_column
    assert decision.trigger_agent == trigger_agent
    assert decision.clears_block is True
    decision.apply_to(card)
    assert card.column_id == target_column
    assert card.retry_count == 0
    assert card.is_blocked is False


def test_blocked_card_cannot_be_recovered_from_initial_column() -> None:
    machine = _machine()
    card = _card("backlog", is_blocked=True)

    with pytest.raises(CardBlockedError):
        machine.transition(card, "coding")


def test_blocked_card_cannot_move_to_terminal_column() -> None:
    machine = _machine()
    card = _card("ready_to_approve", is_blocked=True)

    with pytest.raises(CardBlockedError):
        machine.transition(card, "done")


def test_blocked_card_cannot_process_agent_outcome() -> None:
    machine = _machine()
    card = _card("qa_review", retry_count=2, is_blocked=True)

    with pytest.raises(CardBlockedError):
        machine.transition_on_outcome(card, AgentOutcome.FAIL)


@pytest.mark.parametrize(
    ("outcome", "expected_column", "trigger_agent"),
    [
        (AgentOutcome.PASS, "qa_review", "qa"),
        (AgentOutcome.FAIL, "blocked", None),
        (AgentOutcome.NEEDS_HUMAN, "blocked", None),
        (AgentOutcome.ERROR, "blocked", None),
    ],
)
def test_coding_outcomes_follow_configured_transitions(
    outcome: AgentOutcome,
    expected_column: str,
    trigger_agent: str | None,
) -> None:
    machine = _machine()
    card = _card("coding")

    decision = machine.transition_on_outcome(card, outcome)

    assert decision.next_column == expected_column
    assert decision.trigger_agent == trigger_agent
    assert decision.retry_incremented is False
    assert decision.card_blocked is False
    decision.apply_to(card)
    assert card.column_id == expected_column


def test_qa_pass_moves_to_ready_to_approve() -> None:
    machine = _machine()
    card = _card("qa_review")

    decision = machine.transition_on_outcome(card, AgentOutcome.PASS)

    assert decision == TransitionDecision(next_column="ready_to_approve")


@pytest.mark.parametrize("outcome", [AgentOutcome.NEEDS_HUMAN, AgentOutcome.ERROR])
def test_qa_escalations_move_to_blocked(outcome: AgentOutcome) -> None:
    machine = _machine()

    decision = machine.transition_on_outcome(_card("qa_review"), outcome)

    assert decision.next_column == "blocked"
    assert decision.trigger_agent is None
    assert decision.retry_incremented is False
    assert decision.card_blocked is False


@pytest.mark.parametrize(("retry_count", "expected_retry_count"), [(0, 1), (1, 2)])
def test_qa_fail_below_max_retries_returns_to_coder(
    retry_count: int,
    expected_retry_count: int,
) -> None:
    machine = _machine()
    card = _card("qa_review", retry_count=retry_count)

    decision = machine.transition_on_outcome(card, AgentOutcome.FAIL)

    assert decision.next_column == "coding"
    assert decision.trigger_agent == "coder"
    assert decision.retry_incremented is True
    assert decision.card_blocked is False
    decision.apply_to(card)
    assert card.column_id == "coding"
    assert card.retry_count == expected_retry_count
    assert card.is_blocked is False


@pytest.mark.parametrize("retry_count", [2, 3])
def test_qa_fail_at_or_above_max_retries_blocks_card(retry_count: int) -> None:
    machine = _machine()
    card = _card("qa_review", retry_count=retry_count)

    decision = machine.transition_on_outcome(card, AgentOutcome.FAIL)

    assert decision.next_column == "blocked"
    assert decision.trigger_agent is None
    assert decision.retry_incremented is False
    assert decision.card_blocked is True
    decision.apply_to(card)
    assert card.column_id == "blocked"
    assert card.retry_count == retry_count
    assert card.is_blocked is True


def test_agent_outcome_on_manual_column_is_rejected() -> None:
    machine = _machine()

    with pytest.raises(InvalidTransitionError):
        machine.transition_on_outcome(_card("backlog"), AgentOutcome.PASS)


def test_unknown_current_column_is_rejected() -> None:
    machine = _machine()

    with pytest.raises(InvalidTransitionError):
        machine.transition_on_outcome(_card("missing"), AgentOutcome.PASS)
