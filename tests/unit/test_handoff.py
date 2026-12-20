"""Tests for the HandoffPayload Pydantic contract."""

import json
from typing import Any

import pytest
from pydantic import ValidationError

from src.domain.handoff import HandoffPayload, Verdict

VALID_HANDOFF: dict[str, Any] = {
    "role": "qa",
    "verdict": "FAIL",
    "summary": "Ringkasan hasil eksekusi singkat dan padat.",
    "changed_files": ["src/api/export.py"],
    "commands_run": ["pytest tests/test_export.py"],
    "findings": [
        {
            "file": "src/api/export.py",
            "line": 42,
            "severity": "high",
            "message": "Unhandled empty dataset menyebabkan division by zero.",
        }
    ],
    "artifacts": [],
}


def test_valid_handoff_payload_is_parsed_from_json() -> None:
    payload = HandoffPayload.model_validate_json(json.dumps(VALID_HANDOFF))

    assert payload.role == "qa"
    assert payload.verdict is Verdict.FAIL
    assert payload.summary == "Ringkasan hasil eksekusi singkat dan padat."
    assert payload.changed_files == ["src/api/export.py"]
    assert payload.commands_run == ["pytest tests/test_export.py"]
    assert payload.findings[0].line == 42
    assert payload.artifacts == []
    assert payload.model_dump(mode="json")["verdict"] == "FAIL"


def test_handoff_payload_accepts_future_roles_without_code_changes() -> None:
    payload = HandoffPayload(
        role="product_researcher",
        verdict=Verdict.PASS,
        summary="PRD draft is ready.",
        artifacts=["docs/prd.md"],
    )

    assert payload.role == "product_researcher"
    assert payload.artifacts == ["docs/prd.md"]


def test_handoff_payload_rejects_unknown_verdict() -> None:
    invalid = {**VALID_HANDOFF, "verdict": "MAYBE"}

    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(invalid)


def test_handoff_payload_rejects_extra_fields() -> None:
    invalid = {**VALID_HANDOFF, "unexpected": "value"}

    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(invalid)


@pytest.mark.parametrize("field", ["role", "summary", "verdict"])
def test_handoff_payload_requires_core_fields(field: str) -> None:
    invalid = dict(VALID_HANDOFF)
    invalid.pop(field)

    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(invalid)


@pytest.mark.parametrize("field", ["role", "summary"])
def test_handoff_payload_rejects_empty_required_text(field: str) -> None:
    invalid = {**VALID_HANDOFF, field: ""}

    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(invalid)


def test_handoff_payload_rejects_invalid_finding_line() -> None:
    finding = {**VALID_HANDOFF["findings"][0], "line": 0}
    invalid = {**VALID_HANDOFF, "findings": [finding]}

    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(invalid)


def test_handoff_payload_rejects_extra_finding_fields() -> None:
    finding = {**VALID_HANDOFF["findings"][0], "unexpected": True}
    invalid = {**VALID_HANDOFF, "findings": [finding]}

    with pytest.raises(ValidationError):
        HandoffPayload.model_validate(invalid)
