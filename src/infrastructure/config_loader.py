"""Load agent and workflow configuration from YAML files."""

from pathlib import Path
from typing import ClassVar

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from src.domain.agents import AgentRegistry, AgentRoleDefinition
from src.domain.errors import ConfigError, WorkflowConfigError
from src.domain.workflow import (
    ColumnDefinition,
    ColumnMode,
    ColumnTransitions,
    WorkflowDefinition,
)


class _AgentRoleSchema(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    description: str = ""
    model: str = Field(min_length=1)
    timeout_seconds: int = Field(gt=0)
    instructions: str = Field(min_length=1)
    opencode_agent: str | None = None


class _AgentsFileSchema(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    roles: dict[str, _AgentRoleSchema]


class _TransitionsSchema(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    manual: list[str] = Field(default_factory=list)
    on_pass: str | None = None
    on_fail: str | None = None
    on_needs_human: str | None = None
    on_error: str | None = None
    on_retries_exhausted: str | None = None


class _ColumnSchema(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    label: str = Field(min_length=1)
    mode: ColumnMode
    agent: str | None = None
    initial: bool = False
    terminal: bool = False
    transitions: _TransitionsSchema = Field(default_factory=_TransitionsSchema)


class _WorkflowFileSchema(BaseModel):
    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    description: str = ""
    max_retries: int = Field(default=2, ge=0)
    columns: dict[str, _ColumnSchema]


def _build_column(column_id: str, schema: _ColumnSchema) -> ColumnDefinition:
    transitions = schema.transitions
    return ColumnDefinition(
        id=column_id,
        label=schema.label,
        mode=schema.mode,
        agent=schema.agent,
        initial=schema.initial,
        terminal=schema.terminal,
        transitions=ColumnTransitions(
            manual=tuple(transitions.manual),
            on_pass=transitions.on_pass,
            on_fail=transitions.on_fail,
            on_needs_human=transitions.on_needs_human,
            on_error=transitions.on_error,
            on_retries_exhausted=transitions.on_retries_exhausted,
        ),
    )


class YAMLConfigLoader:
    """Read `configs/agents.yaml` and `configs/workflows/*.yaml` into domain models."""

    def __init__(self, configs_dir: Path) -> None:
        self._configs_dir = configs_dir

    def load_agent_registry(self) -> AgentRegistry:
        """Load and validate the agent role registry."""
        path = self._configs_dir / "agents.yaml"
        raw = self._read_yaml(path, ConfigError)
        try:
            schema = _AgentsFileSchema.model_validate(raw)
        except ValidationError as exc:
            raise ConfigError(f"Invalid agent configuration in {path}: {exc}") from exc

        roles = {
            role_id: AgentRoleDefinition(
                id=role_id,
                description=role.description,
                model=role.model,
                timeout_seconds=role.timeout_seconds,
                instructions=role.instructions,
                opencode_agent=(
                    role.opencode_agent.strip() or None
                    if role.opencode_agent is not None
                    else None
                ),
            )
            for role_id, role in schema.roles.items()
        }
        return AgentRegistry(roles=roles)

    def load_workflow(
        self,
        name: str,
        *,
        agents: AgentRegistry | None = None,
    ) -> WorkflowDefinition:
        """Load a workflow by name and validate its agent references."""
        path = self._configs_dir / "workflows" / f"{name}.yaml"
        raw = self._read_yaml(path, WorkflowConfigError)
        try:
            schema = _WorkflowFileSchema.model_validate(raw)
        except ValidationError as exc:
            raise WorkflowConfigError(
                f"Invalid workflow configuration in {path}: {exc}"
            ) from exc

        columns = {
            column_id: _build_column(column_id, column)
            for column_id, column in schema.columns.items()
        }
        workflow = WorkflowDefinition(
            name=schema.name,
            description=schema.description,
            max_retries=schema.max_retries,
            columns=columns,
        )
        registry = agents if agents is not None else self.load_agent_registry()
        self._validate_agent_references(workflow, registry)
        return workflow

    @staticmethod
    def _read_yaml(path: Path, error_type: type[ConfigError]) -> object:
        if not path.is_file():
            raise error_type(f"Configuration file not found: {path}")
        try:
            data: object = yaml.safe_load(path.read_text(encoding="utf-8"))
            return data
        except (OSError, yaml.YAMLError) as exc:
            raise error_type(f"Unable to read YAML configuration {path}: {exc}") from exc

    @staticmethod
    def _validate_agent_references(
        workflow: WorkflowDefinition, agents: AgentRegistry
    ) -> None:
        for column in workflow.columns.values():
            if column.agent is not None and column.agent not in agents.roles:
                raise WorkflowConfigError(
                    f"Workflow {workflow.name!r} column {column.id!r} "
                    f"references unknown agent role {column.agent!r}"
                )
