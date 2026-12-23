"""Queue contract used by application use cases to schedule agent runs."""

from typing import Protocol
from uuid import UUID


class JobQueue(Protocol):
    """Enqueue work and control signals without exposing the queue backend."""

    async def enqueue_agent_run(self, card_id: UUID, role_id: str) -> None: ...

    async def enqueue_planner_run(self, plan_id: UUID) -> None: ...

    async def request_cancel(self, run_id: UUID) -> None: ...

    async def enqueue_worktree_cleanup(
        self,
        card_id: UUID,
        *,
        keep_branch: bool = False,
    ) -> None: ...
