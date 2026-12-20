"""Queue contract used by application use cases to schedule agent runs."""

from typing import Protocol
from uuid import UUID


class JobQueue(Protocol):
    """Enqueue work without exposing the concrete queue implementation."""

    async def enqueue_agent_run(self, card_id: UUID, role_id: str) -> None: ...
