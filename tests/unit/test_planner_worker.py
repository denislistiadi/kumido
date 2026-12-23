"""Unit tests for planner worker payload helpers."""

from pathlib import Path

from src.domain.plan import PlannerPlanPayload
from src.infrastructure.queue.planner_worker import (
    _drafts_from_payload,
    _load_plan_payload,
)


def _payload() -> PlannerPlanPayload:
    return PlannerPlanPayload.model_validate(
        {
            "summary": "Add CSV export in two steps.",
            "tasks": [
                {
                    "title": "Render CSV",
                    "brief": "Write CSV rows for the report.",
                    "acceptance_criteria": ["Header row present"],
                    "target_files": ["src/report/export.py"],
                    "order": 2,
                },
                {
                    "title": "Parse filters",
                    "brief": "Parse report filter query parameters.",
                    "acceptance_criteria": ["Unknown keys ignored"],
                    "target_files": ["src/report/filters.py"],
                    "order": 1,
                },
            ],
        }
    )


def test_drafts_from_payload_sorts_by_order_and_renumbers_sequentially() -> None:
    drafts = _drafts_from_payload(_payload())

    assert [draft.title for draft in drafts] == ["Parse filters", "Render CSV"]
    assert [draft.order for draft in drafts] == [1, 2]
    assert all(draft.selected for draft in drafts)
    assert len({draft.id for draft in drafts}) == 2
    assert drafts[0].brief == "Parse report filter query parameters."
    assert drafts[0].acceptance_criteria == ["Unknown keys ignored"]
    assert drafts[0].target_files == ["src/report/filters.py"]


async def test_load_plan_payload_reads_strict_json_from_kumido_dir(
    tmp_path: Path,
) -> None:
    payload = _payload()
    metadata = tmp_path / ".kumido"
    metadata.mkdir()
    (metadata / "plan.json").write_text(payload.model_dump_json(), encoding="utf-8")

    loaded, error = await _load_plan_payload(tmp_path)

    assert error is None
    assert loaded == payload


async def test_load_plan_payload_reports_missing_and_invalid_documents(
    tmp_path: Path,
) -> None:
    missing, missing_error = await _load_plan_payload(tmp_path)
    assert missing is None
    assert missing_error is not None
    assert "did not write .kumido/plan.json" in missing_error

    metadata = tmp_path / ".kumido"
    metadata.mkdir()
    plan_path = metadata / "plan.json"
    plan_path.write_text("{broken", encoding="utf-8")
    broken, broken_error = await _load_plan_payload(tmp_path)
    assert broken is None
    assert broken_error is not None
    assert "Invalid .kumido/plan.json" in broken_error

    plan_path.write_text(
        '{"summary": "Plan", "tasks": [], "extra": true}',
        encoding="utf-8",
    )
    invalid, invalid_error = await _load_plan_payload(tmp_path)
    assert invalid is None
    assert invalid_error is not None
    assert "Invalid .kumido/plan.json" in invalid_error
