"""AgentRun entity and run status lifecycle."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class AgentRunStatus(StrEnum):
    """Lifecycle status of an agent execution."""

    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


@dataclass(slots=True)
class AgentRun:
    """A single execution of an agent role against a card."""

    id: UUID
    card_id: UUID
    role_id: str
    model_used: str
    prompt_snapshot: str
    status: AgentRunStatus = AgentRunStatus.PENDING
    log_text: str = ""
    exit_code: int | None = None
    commit_sha: str | None = None
    diff_text: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime | None = None
