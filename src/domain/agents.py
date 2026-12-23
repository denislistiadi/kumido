"""Agent role definitions loaded from `configs/agents.yaml`."""

from collections.abc import Mapping
from dataclasses import dataclass

from src.domain.errors import ConfigError


@dataclass(frozen=True, slots=True)
class AgentRoleDefinition:
    """Configuration for a single agent role."""

    id: str
    model: str
    timeout_seconds: int
    instructions: str
    description: str = ""
    opencode_agent: str | None = None

    def __post_init__(self) -> None:
        if not self.id.strip():
            raise ConfigError("Agent role id must not be blank")
        if not self.model.strip():
            raise ConfigError(f"Agent role {self.id!r} model must not be blank")
        if self.timeout_seconds <= 0:
            raise ConfigError(f"Agent role {self.id!r} timeout_seconds must be positive")
        if not self.instructions.strip():
            raise ConfigError(f"Agent role {self.id!r} instructions must not be blank")


@dataclass(frozen=True, slots=True)
class AgentRegistry:
    """Mapping of role id to its configuration."""

    roles: Mapping[str, AgentRoleDefinition]

    def __post_init__(self) -> None:
        if not self.roles:
            raise ConfigError("Agent registry must define at least one role")
        for role_id, role in self.roles.items():
            if role_id != role.id:
                raise ConfigError(
                    f"Agent registry key {role_id!r} does not match role id {role.id!r}"
                )
