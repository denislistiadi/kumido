"""Card entity and card code formatting."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID


def format_card_code(prefix: str, sequence: int) -> str:
    """Format a project card code as `<PREFIX>-<sequence>`."""
    normalized_prefix = prefix.strip().upper()
    if not normalized_prefix:
        raise ValueError("Card prefix must not be empty")
    if sequence < 1:
        raise ValueError("Card sequence must be at least 1")
    return f"{normalized_prefix}-{sequence}"


@dataclass(slots=True)
class Card:
    """A Kanban card tracked across workflow columns."""

    id: UUID
    project_id: UUID
    code: str
    title: str
    brief: str
    column_id: str
    acceptance_criteria: list[str] = field(default_factory=list)
    branch_name: str | None = None
    worktree_path: str | None = None
    retry_count: int = 0
    is_blocked: bool = False
    plan_id: UUID | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
