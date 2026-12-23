"""Tests for the strict AI planner output contract."""

import pytest
from pydantic import ValidationError

from src.domain.plan import PlannerPlanPayload


def test_parses_valid_planner_output() -> None:
    payload = PlannerPlanPayload.model_validate(
        {
            "summary": "Implement CSV export in the reporting endpoint.",
            "tasks": [
                {
                    "title": "Add CSV serializer",
                    "brief": "Create a CSV response helper in src/api/export.py.",
                    "acceptance_criteria": ["Rows match the filter"],
                    "target_files": ["src/api/export.py"],
                    "order": 1,
                }
            ],
        }
    )

    assert payload.summary == "Implement CSV export in the reporting endpoint."
    assert payload.tasks[0].title == "Add CSV serializer"
    assert payload.tasks[0].acceptance_criteria == ["Rows match the filter"]
    assert payload.tasks[0].target_files == ["src/api/export.py"]
    assert payload.tasks[0].order == 1


@pytest.mark.parametrize(
    ("document", "expected_fragment"),
    [
        (
            {"summary": "Plan", "tasks": [], "extra": True},
            "Extra inputs are not permitted",
        ),
        (
            {"summary": "Plan", "tasks": []},
            "at least 1 item",
        ),
        (
            {"summary": " ", "tasks": [{"title": "Task", "brief": "Brief", "order": 1}]},
            "at least 1 character",
        ),
        (
            {
                "summary": "Plan",
                "tasks": [{"title": "Task", "brief": "Brief", "order": 0}],
            },
            "greater than or equal to 1",
        ),
        (
            {
                "summary": "Plan",
                "tasks": [
                    {
                        "title": "Task",
                        "brief": "Brief",
                        "order": 1,
                        "unexpected": "nope",
                    }
                ],
            },
            "Extra inputs are not permitted",
        ),
    ],
)
def test_rejects_non_conforming_planner_output(
    document: dict[str, object],
    expected_fragment: str,
) -> None:
    with pytest.raises(ValidationError, match=expected_fragment):
        PlannerPlanPayload.model_validate(document)
