"""Tests for YAMLConfigLoader and checked-in YAML synchronization."""

from pathlib import Path

import pytest

from src.domain.errors import ConfigError, WorkflowConfigError
from src.domain.workflow import ColumnMode
from src.infrastructure.config_loader import YAMLConfigLoader

CONFIGS_DIR = Path(__file__).resolve().parents[2] / "configs"

VALID_AGENTS_YAML = """\
roles:
  worker:
    description: Does the work.
    model: opencode/test-worker
    timeout_seconds: 60
    instructions: Complete the task and write handoff.json.
"""


def _write_workflow(root: Path, workflow_yaml: str, name: str = "custom") -> None:
    workflows_dir = root / "workflows"
    workflows_dir.mkdir(parents=True, exist_ok=True)
    (root / "agents.yaml").write_text(VALID_AGENTS_YAML, encoding="utf-8")
    (workflows_dir / f"{name}.yaml").write_text(workflow_yaml, encoding="utf-8")


def test_loads_checked_in_agent_registry() -> None:
    registry = YAMLConfigLoader(CONFIGS_DIR).load_agent_registry()

    assert set(registry.roles) == {"coder", "qa", "planner"}
    coder = registry.roles["coder"]
    assert coder.id == "coder"
    assert coder.model == "opencode/deepseek-v4.1-flash-free"
    assert coder.opencode_agent == "build"
    assert coder.timeout_seconds == 900
    assert ".kumido/handoff.json" in coder.instructions

    qa = registry.roles["qa"]
    assert qa.model == "opencode/deepseek-v4.1-flash-free"
    assert qa.opencode_agent == "build"
    assert qa.timeout_seconds == 300
    assert "NEEDS_HUMAN" in qa.instructions

    planner = registry.roles["planner"]
    assert planner.model == "opencode/deepseek-v4.1-flash-free"
    assert planner.opencode_agent == "build"
    assert planner.timeout_seconds == 300
    assert ".kumido/plan.json" in planner.instructions
    assert "read-only" in planner.instructions.lower()
    assert "Do not write `.kumido/handoff.json`" in planner.instructions


def test_loads_checked_in_engineering_workflow() -> None:
    workflow = YAMLConfigLoader(CONFIGS_DIR).load_workflow("engineering")

    assert workflow.name == "engineering"
    assert workflow.max_retries == 2
    assert workflow.initial_column.id == "backlog"
    assert set(workflow.columns) == {
        "backlog",
        "coding",
        "qa_review",
        "ready_to_approve",
        "blocked",
        "done",
    }

    backlog = workflow.columns["backlog"]
    assert backlog.mode is ColumnMode.MANUAL
    assert backlog.transitions.manual == ("coding",)

    coding = workflow.columns["coding"]
    assert coding.mode is ColumnMode.AGENT
    assert coding.agent == "coder"
    assert coding.transitions.on_pass == "qa_review"
    assert coding.transitions.on_fail == "blocked"
    assert coding.transitions.on_needs_human == "blocked"
    assert coding.transitions.on_error == "blocked"

    qa_review = workflow.columns["qa_review"]
    assert qa_review.mode is ColumnMode.AGENT
    assert qa_review.agent == "qa"
    assert qa_review.transitions.on_pass == "ready_to_approve"
    assert qa_review.transitions.on_fail == "coding"
    assert qa_review.transitions.on_retries_exhausted == "blocked"
    assert qa_review.transitions.on_needs_human == "blocked"
    assert qa_review.transitions.on_error == "blocked"

    ready_to_approve = workflow.columns["ready_to_approve"]
    assert ready_to_approve.mode is ColumnMode.MANUAL
    assert ready_to_approve.transitions.manual == ("done",)

    blocked = workflow.columns["blocked"]
    assert blocked.mode is ColumnMode.MANUAL
    assert blocked.transitions.manual == ("backlog", "coding", "qa_review")
    assert workflow.columns["done"].terminal is True


def test_load_workflow_rejects_unknown_agent_reference(tmp_path: Path) -> None:
    workflow_yaml = """\
name: custom
max_retries: 1
columns:
  backlog:
    label: Backlog
    mode: manual
    initial: true
    transitions:
      manual: [work]
  work:
    label: Work
    mode: agent
    agent: ghost
    transitions:
      on_pass: done
  done:
    label: Done
    mode: manual
    terminal: true
"""
    _write_workflow(tmp_path, workflow_yaml)

    with pytest.raises(WorkflowConfigError, match="unknown agent role"):
        YAMLConfigLoader(tmp_path).load_workflow("custom")


def test_load_workflow_rejects_unknown_target_column(tmp_path: Path) -> None:
    workflow_yaml = """\
name: custom
max_retries: 1
columns:
  backlog:
    label: Backlog
    mode: manual
    initial: true
    transitions:
      manual: [work]
  work:
    label: Work
    mode: agent
    agent: worker
    transitions:
      on_pass: missing
  done:
    label: Done
    mode: manual
    terminal: true
"""
    _write_workflow(tmp_path, workflow_yaml)

    with pytest.raises(WorkflowConfigError, match="unknown column 'missing'"):
        YAMLConfigLoader(tmp_path).load_workflow("custom")


def test_load_workflow_rejects_retry_exhaustion_without_retry_target(
    tmp_path: Path,
) -> None:
    workflow_yaml = """\
name: custom
max_retries: 1
columns:
  backlog:
    label: Backlog
    mode: manual
    initial: true
    transitions:
      manual: [work]
  work:
    label: Work
    mode: agent
    agent: worker
    transitions:
      on_pass: done
      on_retries_exhausted: done
  done:
    label: Done
    mode: manual
    terminal: true
"""
    _write_workflow(tmp_path, workflow_yaml)

    with pytest.raises(WorkflowConfigError, match="on_retries_exhausted"):
        YAMLConfigLoader(tmp_path).load_workflow("custom")


def test_load_workflow_rejects_unknown_transition_key(tmp_path: Path) -> None:
    workflow_yaml = """\
name: custom
max_retries: 1
columns:
  backlog:
    label: Backlog
    mode: manual
    initial: true
    transitions:
      manual: [work]
  work:
    label: Work
    mode: agent
    agent: worker
    transitions:
      on_pass: done
      on_maybe: done
  done:
    label: Done
    mode: manual
    terminal: true
"""
    _write_workflow(tmp_path, workflow_yaml)

    with pytest.raises(WorkflowConfigError, match="Invalid workflow configuration"):
        YAMLConfigLoader(tmp_path).load_workflow("custom")


def test_load_workflow_requires_exactly_one_initial_column(tmp_path: Path) -> None:
    workflow_yaml = """\
name: custom
max_retries: 1
columns:
  backlog:
    label: Backlog
    mode: manual
    transitions:
      manual: [done]
  done:
    label: Done
    mode: manual
    terminal: true
"""
    _write_workflow(tmp_path, workflow_yaml)

    with pytest.raises(WorkflowConfigError, match="exactly one initial column"):
        YAMLConfigLoader(tmp_path).load_workflow("custom")


def test_load_workflow_reports_missing_file(tmp_path: Path) -> None:
    with pytest.raises(WorkflowConfigError, match="not found"):
        YAMLConfigLoader(tmp_path).load_workflow("missing")


def test_load_agent_registry_accepts_optional_opencode_agent(tmp_path: Path) -> None:
    (tmp_path / "agents.yaml").write_text(
        """\
roles:
  defaulted:
    model: opencode/test-defaulted
    timeout_seconds: 30
    instructions: Complete the task.
  named:
    opencode_agent: build
    model: opencode/test-named
    timeout_seconds: 30
    instructions: Complete the task.
  blank:
    opencode_agent: "   "
    model: opencode/test-blank
    timeout_seconds: 30
    instructions: Complete the task.
""",
        encoding="utf-8",
    )

    registry = YAMLConfigLoader(tmp_path).load_agent_registry()

    assert registry.roles["defaulted"].opencode_agent is None
    assert registry.roles["named"].opencode_agent == "build"
    assert registry.roles["blank"].opencode_agent is None


def test_load_agent_registry_rejects_invalid_timeout(tmp_path: Path) -> None:
    (tmp_path / "agents.yaml").write_text(
        """\
roles:
  worker:
    model: opencode/test-worker
    timeout_seconds: 0
    instructions: Do the work.
""",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError, match="Invalid agent configuration"):
        YAMLConfigLoader(tmp_path).load_agent_registry()
