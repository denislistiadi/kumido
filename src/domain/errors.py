"""Typed domain errors shared across the pure domain layer."""

from uuid import UUID


class DomainError(Exception):
    """Base class for all Kumido domain errors."""


class ConfigError(DomainError):
    """Raised when agent or workflow configuration is invalid."""


class WorkflowConfigError(ConfigError):
    """Raised when a workflow definition violates its invariants."""


class CardNotFoundError(DomainError):
    """Raised when a card cannot be found."""

    def __init__(self, card_id: UUID) -> None:
        self.card_id = card_id
        super().__init__(f"Card not found: {card_id}")


class CardBlockedError(DomainError):
    """Raised when a blocked card is asked to transition."""


class InvalidTransitionError(DomainError):
    """Raised when the workflow does not allow the requested transition."""
