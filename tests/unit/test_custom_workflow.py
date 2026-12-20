"""Tests that a custom research workflow runs without state machine changes."""

from pathlib import Path
from uuid import uuid4

from src.domain.entities.card import Card
from src.domain.state_machine import AgentOutcome, WorkflowStateMachine
from src.infrastructure.config_loader import YAMLConfigLoader

AGENTS_YAML = """\
roles:
  product_researcher:
    description: Researches product problems.
    model: opencode/test-research
    timeout_seconds: 600
    instructions: Produce research notes and write handoff.json.
"""

WORKFLOW_YAML = """\
name: product_research
description: Research workflow with a custom research column.
max_retries: 1
columns:
  backlog:
    label: Backlog
    mode: manual
    initial: true
    transitions:
      manual: [research]
  research:
    label: Research
    mode: agent
    agent: product_researcher
    transitions:
      on_pass: review
      on_fail: research
      on_retries_exhausted: blocked
      on_needs_human: blocked
      on_error: blocked
  review:
    label: Review
    mode: manual
    transitions:
      manual: [done]
  blocked:
    label: Blocked
    mode: manual
  done:
    label: Done
    mode: manual
    terminal: true
"""


def _load_machine(root: Path) -> WorkflowStateMachine:
    workflows_dir = root / "workflows"
    workflows_dir.mkdir(parents=True, exist_ok=True)
    (root / "agents.yaml").write_text(AGENTS_YAML, encoding="utf-8")
    (workflows_dir / "product_research.yaml").write_text(
        WORKFLOW_YAML,
        encoding="utf-8",
    )
    workflow = YAMLConfigLoader(root).load_workflow("product_research")
    return WorkflowStateMachine(workflow)


def _card(column_id: str = "backlog") -> Card:
    return Card(
        id=uuid4(),
        project_id=uuid4(),
        code="KMD-7",
        title="Research onboarding",
        brief="Explore onboarding friction.",
        column_id=column_id,
    )


def test_custom_research_column_transitions_without_state_machine_changes(
    tmp_path: Path,
) -> None:
    machine = _load_machine(tmp_path)
    card = _card()

    decision = machine.transition(card, "research")
    assert decision.next_column == "research"
    assert decision.trigger_agent == "product_researcher"
    decision.apply_to(card)

    decision = machine.transition_on_outcome(card, AgentOutcome.PASS)
    assert decision.next_column == "review"
    assert decision.trigger_agent is None
    decision.apply_to(card)

    decision = machine.transition(card, "done")
    assert decision.next_column == "done"
    decision.apply_to(card)
    assert card.column_id == "done"


def test_custom_retry_loop_uses_workflow_max_retries(tmp_path: Path) -> None:
    machine = _load_machine(tmp_path)
    card = _card("research")

    decision = machine.transition_on_outcome(card, AgentOutcome.FAIL)
    assert decision.next_column == "research"
    assert decision.trigger_agent == "product_researcher"
    assert decision.retry_incremented is True
    decision.apply_to(card)
    assert card.retry_count == 1

    decision = machine.transition_on_outcome(card, AgentOutcome.FAIL)
    assert decision.next_column == "blocked"
    assert decision.trigger_agent is None
    assert decision.card_blocked is True
    decision.apply_to(card)
    assert card.is_blocked is True
