"""Build the self-contained prompt injected into every agent execution."""

import json
from collections.abc import Sequence

from src.domain.agents import AgentRoleDefinition
from src.domain.entities.card import Card
from src.domain.entities.handoff_report import HandoffReport
from src.domain.handoff import HandoffPayload


class AgentPromptBuilder:
    """Compose role instructions, card context, history, and handoff contract."""

    def build(
        self,
        *,
        card: Card,
        role: AgentRoleDefinition,
        previous_handoffs: Sequence[HandoffReport],
    ) -> str:
        lines: list[str] = [
            f"# Agent Role: {role.id}",
            role.instructions.strip(),
            "",
            f"# Card {card.code}: {card.title}",
            "",
            "## Brief",
            card.brief.strip() or "(no brief provided)",
            "",
            "## Acceptance Criteria",
        ]
        if card.acceptance_criteria:
            lines.extend(f"- {criterion}" for criterion in card.acceptance_criteria)
        else:
            lines.append("- (none specified)")

        lines.extend(
            [
                "",
                f"Current retry count: {card.retry_count}",
                "",
                "## Previous Handoffs",
            ]
        )
        lines.extend(self._format_handoffs(previous_handoffs))
        lines.extend(
            [
                "",
                "## Required Handoff",
                "Before you finish, write `.kumido/handoff.json` in the worktree root as "
                "valid JSON matching the HandoffPayload schema below.",
                f"Set `role` to {json.dumps(role.id)} and `verdict` to PASS, FAIL, or "
                "NEEDS_HUMAN. Include a concise `summary` and all concrete `findings` "
                "(file, line, severity, message) when reporting defects.",
                "```json",
                json.dumps(HandoffPayload.model_json_schema(), indent=2, sort_keys=True),
                "```",
            ]
        )
        return "\n".join(lines)

    @staticmethod
    def _format_handoffs(previous_handoffs: Sequence[HandoffReport]) -> list[str]:
        if not previous_handoffs:
            return ["No previous handoffs for this card."]
        lines: list[str] = []
        for report in previous_handoffs:
            lines.append(f"### {report.role_id} — {report.verdict.value}")
            lines.append(f"Summary: {report.payload.summary}")
            if report.payload.changed_files:
                lines.append("Changed files: " + ", ".join(report.payload.changed_files))
            if report.payload.commands_run:
                lines.append("Commands run: " + "; ".join(report.payload.commands_run))
            if report.payload.findings:
                lines.append("Findings:")
                for finding in report.payload.findings:
                    lines.append(
                        f"- [{finding.severity}] {finding.file}:{finding.line} — "
                        f"{finding.message}"
                    )
            if report.payload.artifacts:
                lines.append("Artifacts: " + ", ".join(report.payload.artifacts))
            lines.append("")
        if lines and lines[-1] == "":
            lines.pop()
        return lines
