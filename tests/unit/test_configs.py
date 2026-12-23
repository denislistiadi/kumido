"""Validate the checked-in YAML configuration files."""

from pathlib import Path
from typing import Any

import yaml

CONFIGS_DIR = Path(__file__).resolve().parents[2] / "configs"


def _load_yaml(relative_path: str) -> dict[str, Any]:
    data = yaml.safe_load((CONFIGS_DIR / relative_path).read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def test_agent_registry_defines_coder_qa_and_planner() -> None:
    roles = _load_yaml("agents.yaml")["roles"]

    for role_id in ("coder", "qa", "planner"):
        role = roles[role_id]
        assert role["model"] == "opencode/deepseek-v4.1-flash-free"
        assert role["opencode_agent"] == "build"
        assert isinstance(role["timeout_seconds"], int)
        assert role["timeout_seconds"] > 0
        assert isinstance(role["instructions"], str)
        assert role["instructions"].strip()

    assert roles["qa"]["timeout_seconds"] == 300
    assert roles["planner"]["timeout_seconds"] == 300
    assert ".kumido/plan.json" in roles["planner"]["instructions"]


def test_agent_registry_documents_future_roles_as_comments() -> None:
    raw = (CONFIGS_DIR / "agents.yaml").read_text(encoding="utf-8")
    roles = _load_yaml("agents.yaml")["roles"]

    assert "product_researcher:" in raw
    assert "marketing:" in raw
    assert "product_researcher" not in roles
    assert "marketing" not in roles


def test_workflow_matches_default_engineering_rules() -> None:
    workflow = _load_yaml("workflows/engineering.yaml")
    columns = workflow["columns"]

    assert workflow["name"] == "engineering"
    assert workflow["max_retries"] == 2

    assert columns["backlog"]["mode"] == "manual"
    assert "coding" in columns["backlog"]["transitions"]["manual"]

    coding = columns["coding"]
    assert coding["mode"] == "agent"
    assert coding["agent"] == "coder"
    assert coding["transitions"]["on_pass"] == "qa_review"
    assert coding["transitions"]["on_error"] == "blocked"

    qa_review = columns["qa_review"]
    assert qa_review["mode"] == "agent"
    assert qa_review["agent"] == "qa"
    assert qa_review["transitions"]["on_pass"] == "ready_to_approve"
    assert qa_review["transitions"]["on_fail"] == "coding"
    assert qa_review["transitions"]["on_retries_exhausted"] == "blocked"
    assert qa_review["transitions"]["on_error"] == "blocked"

    assert "done" in columns["ready_to_approve"]["transitions"]["manual"]

    blocked = columns["blocked"]
    assert blocked["mode"] == "manual"
    assert blocked["transitions"]["manual"] == ["backlog", "coding", "qa_review"]
    assert columns["done"]["terminal"] is True


def test_workflow_references_defined_agents_and_columns() -> None:
    roles = _load_yaml("agents.yaml")["roles"]
    columns = _load_yaml("workflows/engineering.yaml")["columns"]

    for column_id, column in columns.items():
        if column["mode"] == "agent":
            assert column["agent"] in roles

        for transition, target in column.get("transitions", {}).items():
            targets = target if transition == "manual" else [target]
            for target_column in targets:
                assert target_column in columns, (
                    f"{column_id}.{transition} points to unknown column {target_column}"
                )
