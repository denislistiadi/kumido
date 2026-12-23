"""Typed domain errors shared across the pure domain layer."""

from uuid import UUID


class DomainError(Exception):
    """Base class for all Kumido domain errors."""


class ConfigError(DomainError):
    """Raised when agent or workflow configuration is invalid."""


class WorkflowConfigError(ConfigError):
    """Raised when a workflow definition violates its invariants."""


class InvalidInputError(DomainError):
    """Raised when an application use case receives invalid input."""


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


class RunNotFoundError(DomainError):
    """Raised when an agent run cannot be found."""

    def __init__(self, run_id: UUID) -> None:
        self.run_id = run_id
        super().__init__(f"Run not found: {run_id}")


class PlanNotFoundError(DomainError):
    """Raised when an AI planner plan cannot be found."""

    def __init__(self, plan_id: UUID) -> None:
        self.plan_id = plan_id
        super().__init__(f"Plan not found: {plan_id}")


class PlanStateError(DomainError):
    """Raised when a plan action is not allowed in its current status."""

    def __init__(self, plan_id: UUID, status: str, action: str) -> None:
        self.plan_id = plan_id
        self.status = status
        super().__init__(f"Plan {plan_id} in status {status} cannot {action}")


class PlanSelectionError(DomainError):
    """Raised when an approval has no selected draft card to create."""


class RunNotCancellableError(DomainError):
    """Raised when a terminal agent run is asked to cancel."""

    def __init__(self, run_id: UUID, status: str) -> None:
        self.run_id = run_id
        self.status = status
        super().__init__(f"Run {run_id} in status {status} cannot be cancelled")


class CardBlockedError(DomainError):
    """Raised when a blocked card is asked to transition."""


class InvalidTransitionError(DomainError):
    """Raised when the workflow does not allow the requested transition."""


class WorktreeError(DomainError):
    """Raised when a git repository or worktree operation fails."""


class InvalidProjectDirectoryError(DomainError):
    """Raised when a local project directory path is invalid or escapes the root."""


class BranchApprovalError(DomainError):
    """Raised when a card branch cannot be approved or merged safely."""


class WorkingTreeDirtyError(BranchApprovalError):
    """Raised when merging into a checked-out dirty default branch is unsafe."""

    def __init__(self, branch: str) -> None:
        self.branch = branch
        super().__init__(
            f"Local repository working tree on branch {branch!r} has uncommitted changes. "
            "Commit or stash them before approving merge so local changes are not overwritten."
        )


class RunnerError(DomainError):
    """Raised when an agent CLI process cannot be started or managed."""


class RunnerTimeoutError(RunnerError):
    """Raised when an agent CLI run exceeds its configured timeout."""

    def __init__(self, timeout_seconds: float) -> None:
        self.timeout_seconds = timeout_seconds
        super().__init__(f"Agent run timed out after {timeout_seconds:g} seconds")


class RunnerCancelledError(RunnerError):
    """Raised when an agent CLI run is cancelled before completion."""
