"""Project entity."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

DEFAULT_CARD_PREFIX = "KMD"


@dataclass(slots=True)
class Project:
    """A Kumido project and its card-code allocation settings."""

    id: UUID
    name: str
    slug: str
    repo_url: str
    card_prefix: str = DEFAULT_CARD_PREFIX
    next_card_seq: int = 1
    default_branch: str = "main"
    workflow_name: str = "engineering"
    created_at: datetime | None = None
    updated_at: datetime | None = None
