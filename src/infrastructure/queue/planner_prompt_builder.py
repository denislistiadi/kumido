"""Build prompts for the read-only AI planner, including revision context."""

import json

from src.domain.agents import AgentRoleDefinition
from src.domain.entities.plan import Plan
from src.domain.plan import PlannerPlanPayload


class PlannerPromptBuilder:
    """Compose planner instructions, feature request, prior plan, and feedback."""

    def build(self, *, plan: Plan, role: AgentRoleDefinition) -> str:
        lines: list[str] = [
            f"# Agent Role: {role.id}",
            role.instructions.strip(),
            "",
            "# Feature Request",
            plan.prompt.strip(),
            "",
            "# Repository Inspection",
            "Inspect the repository structure and existing files in this worktree.",
            "Treat every source file as read-only: do not modify anything outside",
            "`.kumido/plan.json` and do not commit or create git branches.",
            "Reference concrete files and components from the repository in every task.",
        ]

        if plan.revision_count > 0 or plan.draft_cards or plan.feedback_history:
            lines.extend(
                [
                    "",
                    "# Previous Draft Plan",
                    json.dumps(
                        self._render_previous_plan(plan),
                        indent=2,
                        sort_keys=True,
                    ),
                    "",
                    "# Human Revision Feedback",
                ]
            )
            if plan.feedback_history:
                lines.extend(
                    f"- {feedback}" for feedback in plan.feedback_history
                )
                lines.append(
                    f"Latest feedback to address: {plan.feedback_history[-1]}"
                )
            else:
                lines.append("Retry the failed drafting attempt without new feedback.")

        lines.extend(
            [
                "",
                "# Required Output",
                "Write ONLY `.kumido/plan.json` in this worktree root as strict JSON",
                "matching this schema (no markdown fences, extra keys, or comments):",
                "```json",
                json.dumps(
                    PlannerPlanPayload.model_json_schema(),
                    indent=2,
                    sort_keys=True,
                ),
                "```",
                "Rules: `summary` is a concise technical approach; `tasks` has 1..N",
                "items ordered by `order` starting at 1; every task includes title,",
                "brief, acceptance_criteria, target_files, and order.",
                "Do not write `.kumido/handoff.json`.",
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def _render_previous_plan(plan: Plan) -> dict[str, object]:
        return {
            "summary": plan.summary,
            "tasks": [
                {
                    "title": card.title,
                    "brief": card.brief,
                    "acceptance_criteria": list(card.acceptance_criteria),
                    "target_files": list(card.target_files),
                    "order": card.order,
                }
                for card in sorted(plan.draft_cards, key=lambda card: card.order)
            ],
        }
