"""HandoffReport entity."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from src.domain.handoff import HandoffPayload, Verdict


@dataclass(slots=True)
class HandoffReport:
    """A validated handoff written by an agent run."""

    id: UUID
    run_id: UUID
    card_id: UUID
    role_id: str
    verdict: Verdict
    payload: HandoffPayload
    created_at: datetime | None = None
