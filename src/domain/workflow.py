"""Config-driven workflow definitions: columns, modes, and transitions."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from src.domain.errors import WorkflowConfigError


class ColumnMode(StrEnum):
    """Whether a column is driven by a human or by an agent run."""

    MANUAL = "manual"
    AGENT = "agent"


@dataclass(frozen=True, slots=True)
class ColumnTransitions:
    """Transitions declared by a single workflow column."""

    manual: tuple[str, ...] = ()
    on_pass: str | None = None
    on_fail: str | None = None
    on_needs_human: str | None = None
    on_error: str | None = None
    on_retries_exhausted: str | None = None


@dataclass(frozen=True, slots=True)
class ColumnDefinition:
    """A Kanban column and the transitions it allows."""

    id: str
    label: str
    mode: ColumnMode
    agent: str | None = None
    initial: bool = False
    terminal: bool = False
    transitions: ColumnTransitions = field(default_factory=ColumnTransitions)

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise WorkflowConfigError("Column id must not be blank")
        if not self.label.strip():
            raise WorkflowConfigError(f"Column {self.id!r} label must not be blank")

        transitions = self.transitions
        agent_targets = (
            transitions.on_pass,
            transitions.on_fail,
            transitions.on_needs_human,
            transitions.on_error,
            transitions.on_retries_exhausted,
        )
        has_agent_transitions = any(target is not None for target in agent_targets)

        if self.mode is ColumnMode.AGENT:
            if self.agent is None or not self.agent.strip():
                raise WorkflowConfigError(
                    f"Agent column {self.id!r} must reference an agent role"
                )
            if transitions.manual:
                raise WorkflowConfigError(
                    f"Agent column {self.id!r} must not define manual transitions"
                )
        elif self.agent is not None:
            raise WorkflowConfigError(f"Manual column {self.id!r} must not configure an agent")
        elif has_agent_transitions:
            raise WorkflowConfigError(
                f"Manual column {self.id!r} must not define agent transitions"
            )

        if self.terminal and (transitions.manual or has_agent_transitions):
            raise WorkflowConfigError(
                f"Terminal column {self.id!r} must not define transitions"
            )
        if transitions.on_retries_exhausted is not None and transitions.on_fail is None:
            raise WorkflowConfigError(
                f"Column {self.id!r} defines on_retries_exhausted without on_fail"
            )


@dataclass(frozen=True, slots=True)
class WorkflowDefinition:
    """A validated workflow loaded from YAML."""

    name: str
    columns: Mapping[str, ColumnDefinition]
    description: str = ""
    max_retries: int = 2

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise WorkflowConfigError("Workflow name must not be blank")
        if self.max_retries < 0:
            raise WorkflowConfigError(
                f"Workflow {self.name!r} max_retries must be zero or greater"
            )
        if not self.columns:
            raise WorkflowConfigError(
                f"Workflow {self.name!r} must define at least one column"
            )

        initial_columns: list[str] = []
        for column_id, column in self.columns.items():
            if column_id != column.id:
                raise WorkflowConfigError(
                    f"Column mapping key {column_id!r} does not match column id {column.id!r}"
                )
            if column.initial:
                initial_columns.append(column_id)
            self._validate_targets(column)

        if len(initial_columns) != 1:
            raise WorkflowConfigError(
                f"Workflow {self.name!r} must define exactly one initial column"
            )
        if self.columns[initial_columns[0]].terminal:
            raise WorkflowConfigError(
                f"Workflow {self.name!r} initial column must not be terminal"
            )

    @property
    def initial_column(self) -> ColumnDefinition:
        """Return the single column where new cards start."""
        for column in self.columns.values():
            if column.initial:
                return column
        raise WorkflowConfigError(f"Workflow {self.name!r} has no initial column")

    def _validate_targets(self, column: ColumnDefinition) -> None:
        transitions = column.transitions
        for manual_target in transitions.manual:
            self._ensure_target_exists(column, "manual", manual_target)
        for trigger, outcome_target in (
            ("on_pass", transitions.on_pass),
            ("on_fail", transitions.on_fail),
            ("on_needs_human", transitions.on_needs_human),
            ("on_error", transitions.on_error),
            ("on_retries_exhausted", transitions.on_retries_exhausted),
        ):
            if outcome_target is not None:
                self._ensure_target_exists(column, trigger, outcome_target)

    def _ensure_target_exists(
        self, column: ColumnDefinition, trigger: str, target: str
    ) -> None:
        if target not in self.columns:
            raise WorkflowConfigError(
                f"Column {column.id!r} transition {trigger!r} targets unknown column {target!r}"
            )
