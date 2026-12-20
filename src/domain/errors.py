"""Typed domain errors shared across the pure domain layer."""

from uuid import UUID


class DomainError(Exception):
    """Base class for all Kumido domain errors."""


class ConfigError(DomainError):
    """Raised when agent or workflow configuration is invalid."""


class WorkflowConfigError(ConfigError):
    """Raised when a workflow definition violates its invariants."""


class ProjectNotFoundError(DomainError):
    """Raised when a project cannot be found."""

    def __init__(self, project_id: UUID) -> None:
        self.project_id = project_id
        super().__init__(f"Project not found: {project_id}")


class CardNotFoundError(DomainError):
    """Raised when a card cannot be found."""

    def __init__(self, card_id: UUID) -> None:
        self.card_id = card_id
        super().__init__(f"Card not found: {card_id}")


class CardBlockedError(DomainError):
    """Raised when a blocked card is asked to transition."""


class InvalidTransitionError(DomainError):
    """Raised when the workflow does not allow the requested transition."""


class WorktreeError(DomainError):
    """Raised when a git repository or worktree operation fails."""


class RunnerError(DomainError):
    """Raised when an agent CLI process cannot be started or managed."""


class RunnerTimeoutError(RunnerError):
    """Raised when an agent CLI run exceeds its configured timeout."""

    def __init__(self, timeout_seconds: float) -> None:
        self.timeout_seconds = timeout_seconds
        super().__init__(f"Agent run timed out after {timeout_seconds:g} seconds")


class RunnerCancelledError(RunnerError):
    """Raised when an agent CLI run is cancelled before completion."""
