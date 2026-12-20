"""AuditEvent entity."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID


@dataclass(slots=True)
class AuditEvent:
    """An auditable action taken by a human, the system, or an agent."""

    id: UUID
    card_id: UUID | None
    actor: str
    event_type: str
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: datetime | None = None
