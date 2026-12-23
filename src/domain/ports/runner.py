"""Agent runner contract used by application use cases to execute roles."""

from asyncio import Event
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from src.domain.handoff import HandoffPayload, Verdict

LogCallback = Callable[[str], Awaitable[None]]


@dataclass(frozen=True, slots=True)
class AgentRunRequest:
    """Inputs required to execute one agent role inside a card worktree."""

    role_id: str
    model: str
    prompt: str
    worktree_path: Path
    timeout_seconds: float
    require_handoff: bool = True
    opencode_agent: str | None = None


@dataclass(frozen=True, slots=True)
class AgentRunResult:
    """Structured outcome of an agent CLI run, including validated handoff."""

    exit_code: int
    verdict: Verdict
    handoff: HandoffPayload | None
    diagnostic: str | None
    duration_seconds: float


class AgentRunner(Protocol):
    """Execute an agent CLI and return its validated handoff outcome."""

    async def run(
        self,
        request: AgentRunRequest,
        *,
        on_log: LogCallback | None = None,
        cancel_event: Event | None = None,
    ) -> AgentRunResult: ...
