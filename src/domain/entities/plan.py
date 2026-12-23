"""Plan entity and planner draft card state."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class PlanStatus(StrEnum):
    """Lifecycle of an AI planner plan."""

    DRAFTING = "DRAFTING"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    APPROVED = "APPROVED"
    FAILED = "FAILED"
    DISCARDED = "DISCARDED"


@dataclass(slots=True)
class PlanDraftCard:
    """An editable draft task produced by the planner before approval."""

    id: UUID
    title: str
    brief: str
    acceptance_criteria: list[str] = field(default_factory=list)
    target_files: list[str] = field(default_factory=list)
    selected: bool = True
    order: int = 1


@dataclass(slots=True)
class Plan:
    """A feature plan proposed by the AI planner for human review."""

    id: UUID
    project_id: UUID
    prompt: str
    status: PlanStatus = PlanStatus.DRAFTING
    summary: str = ""
    draft_cards: list[PlanDraftCard] = field(default_factory=list)
    revision_count: int = 0
    feedback_history: list[str] = field(default_factory=list)
    log_text: str = ""
    error_message: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
