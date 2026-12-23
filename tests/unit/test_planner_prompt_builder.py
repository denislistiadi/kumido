"""Unit tests for the AI planner prompt builder."""

from uuid import uuid4

from src.domain.agents import AgentRoleDefinition
from src.domain.entities.plan import Plan, PlanDraftCard, PlanStatus
from src.infrastructure.queue.planner_prompt_builder import PlannerPromptBuilder


def _role() -> AgentRoleDefinition:
    return AgentRoleDefinition(
        id="planner",
        model="opencode/test-planner",
        timeout_seconds=300,
        instructions="Inspect the repository read-only and write .kumido/plan.json.",
    )


def _plan(**overrides: object) -> Plan:
    values: dict[str, object] = {
        "id": uuid4(),
        "project_id": uuid4(),
        "prompt": "Add CSV export to the reporting endpoint.",
    }
    values.update(overrides)
    return Plan(**values)  # type: ignore[arg-type]


def test_initial_prompt_includes_request_role_and_strict_output_schema() -> None:
    prompt = PlannerPromptBuilder().build(plan=_plan(), role=_role())

    assert "# Agent Role: planner" in prompt
    assert "Inspect the repository read-only and write .kumido/plan.json." in prompt
    assert "Add CSV export to the reporting endpoint." in prompt
    assert "read-only" in prompt
    assert ".kumido/plan.json" in prompt
    assert "Do not write `.kumido/handoff.json`." in prompt
    assert '"acceptance_criteria"' in prompt
    assert '"target_files"' in prompt
    assert '"order"' in prompt
    assert "# Previous Draft Plan" not in prompt
    assert "# Human Revision Feedback" not in prompt


def test_revision_prompt_includes_previous_plan_and_feedback_history() -> None:
    plan = _plan(
        status=PlanStatus.DRAFTING,
        summary="Split parsing and rendering.",
        draft_cards=[
            PlanDraftCard(
                id=uuid4(),
                title="Add parser",
                brief="Parse filter query parameters.",
                acceptance_criteria=["Empty filters accepted"],
                target_files=["src/report/filters.py"],
                selected=True,
                order=2,
            ),
            PlanDraftCard(
                id=uuid4(),
                title="Render CSV",
                brief="Write CSV rows for the report.",
                acceptance_criteria=["Header row present"],
                target_files=["src/report/export.py"],
                selected=True,
                order=1,
            ),
        ],
        revision_count=2,
        feedback_history=["Cover empty datasets.", "Keep existing JSON output unchanged."],
    )

    prompt = PlannerPromptBuilder().build(plan=plan, role=_role())

    assert "# Previous Draft Plan" in prompt
    assert "Split parsing and rendering." in prompt
    assert '"title": "Render CSV"' in prompt
    assert '"title": "Add parser"' in prompt
    assert prompt.index('"title": "Render CSV"') < prompt.index('"title": "Add parser"')
    assert "- Cover empty datasets." in prompt
    assert "- Keep existing JSON output unchanged." in prompt
    assert (
        "Latest feedback to address: Keep existing JSON output unchanged." in prompt
    )


def test_retry_prompt_without_feedback_uses_retry_context() -> None:
    plan = _plan(
        revision_count=1,
        feedback_history=[],
    )

    prompt = PlannerPromptBuilder().build(plan=plan, role=_role())

    assert "# Previous Draft Plan" in prompt
    assert "Retry the failed drafting attempt without new feedback." in prompt
