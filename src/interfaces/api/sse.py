"""SSE log streaming with historical replay and Redis Pub/Sub live tailing."""

import json
import time
from collections.abc import AsyncIterator
from contextlib import suppress
from uuid import UUID

from sse_starlette import EventSourceResponse, ServerSentEvent

from src.domain.entities.agent_run import AgentRun, AgentRunStatus
from src.domain.entities.plan import Plan, PlanStatus
from src.domain.errors import RunNotFoundError
from src.infrastructure.db.repositories import SqlAgentRunRepository, SqlPlanRepository
from src.infrastructure.log_sanitize import strip_ansi
from src.infrastructure.queue.arq_queue import (
    LOG_STREAM_EOF,
    log_channel,
    plan_log_channel,
)
from src.interfaces.api.deps import ApiState

SSE_PING_INTERVAL_SECONDS = 15
_STATUS_POLL_INTERVAL_SECONDS = 2.0
_PUBSUB_POLL_TIMEOUT_SECONDS = 1.0
_TERMINAL_STATUSES = frozenset(
    {
        AgentRunStatus.COMPLETED,
        AgentRunStatus.FAILED,
        AgentRunStatus.CANCELLED,
    }
)
_PLAN_TERMINAL_STATUSES = frozenset(
    {
        PlanStatus.READY_FOR_REVIEW,
        PlanStatus.FAILED,
        PlanStatus.APPROVED,
        PlanStatus.DISCARDED,
    }
)
_PLAN_STATUS_POLL_INTERVAL_SECONDS = 1.0


def _status_event(run: AgentRun) -> ServerSentEvent:
    payload = {
        "run_id": str(run.id),
        "status": run.status.value,
        "exit_code": run.exit_code,
    }
    return ServerSentEvent(
        event="status",
        data=json.dumps(payload, separators=(",", ":")),
    )


def _log_event(line: str) -> ServerSentEvent:
    return ServerSentEvent(event="log", data=strip_ansi(line))


async def _load_run(state: ApiState, run_id: UUID) -> AgentRun | None:
    async with state.session_factory() as session:
        return await SqlAgentRunRepository(session).get_by_id(run_id)


async def stream_run_events(
    run_id: UUID,
    state: ApiState,
) -> AsyncIterator[ServerSentEvent]:
    """Replay persisted logs, follow Redis Pub/Sub, then emit a closing status."""
    pubsub = state.redis.pubsub()
    channel = log_channel(run_id)
    await pubsub.subscribe(channel)
    try:
        run = await _load_run(state, run_id)
        if run is None:
            raise RunNotFoundError(run_id)

        for line in run.log_text.splitlines():
            yield _log_event(line)

        if run.status in _TERMINAL_STATUSES:
            yield _status_event(run)
            return

        last_status_check = time.monotonic()
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True,
                timeout=_PUBSUB_POLL_TIMEOUT_SECONDS,
            )
            if message is not None:
                if message.get("type") != "message":
                    continue
                raw = message.get("data")
                data = (
                    raw.decode("utf-8", errors="replace")
                    if isinstance(raw, bytes)
                    else str(raw)
                )
                if data == LOG_STREAM_EOF:
                    latest = await _load_run(state, run_id)
                    if latest is None:
                        return
                    if latest.status in _TERMINAL_STATUSES:
                        yield _status_event(latest)
                        return
                    continue
                yield _log_event(data)
                continue

            now = time.monotonic()
            if now - last_status_check < _STATUS_POLL_INTERVAL_SECONDS:
                continue
            last_status_check = now
            latest = await _load_run(state, run_id)
            if latest is None:
                return
            if latest.status in _TERMINAL_STATUSES:
                yield _status_event(latest)
                return
    finally:
        with suppress(Exception):
            await pubsub.unsubscribe(channel)
        with suppress(Exception):
            await pubsub.aclose()  # type: ignore[no-untyped-call]


def run_log_stream_response(
    run_id: UUID,
    state: ApiState,
) -> EventSourceResponse:
    """Build the SSE response for one agent run with periodic heartbeats."""
    return EventSourceResponse(
        stream_run_events(run_id, state),
        ping=SSE_PING_INTERVAL_SECONDS,
    )


def _plan_status_event(plan: Plan) -> ServerSentEvent:
    payload = {
        "plan_id": str(plan.id),
        "status": plan.status.value,
    }
    return ServerSentEvent(
        event="status",
        data=json.dumps(payload, separators=(",", ":")),
    )


async def _load_plan(state: ApiState, plan_id: UUID) -> Plan | None:
    async with state.session_factory() as session:
        return await SqlPlanRepository(session).get_by_id(plan_id)


async def stream_plan_events(
    plan_id: UUID,
    state: ApiState,
) -> AsyncIterator[ServerSentEvent]:
    """Replay plan logs, follow Redis Pub/Sub, and close on terminal status."""
    pubsub = state.redis.pubsub()
    channel = plan_log_channel(plan_id)
    await pubsub.subscribe(channel)
    try:
        plan = await _load_plan(state, plan_id)
        if plan is None:
            return
        for line in plan.log_text.splitlines():
            yield _log_event(line)
        if plan.status in _PLAN_TERMINAL_STATUSES:
            yield _plan_status_event(plan)
            return

        last_status_check = time.monotonic()
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True,
                timeout=_PUBSUB_POLL_TIMEOUT_SECONDS,
            )
            if message is not None:
                if message.get("type") != "message":
                    continue
                raw = message.get("data")
                data = (
                    raw.decode("utf-8", errors="replace")
                    if isinstance(raw, bytes)
                    else str(raw)
                )
                if data == LOG_STREAM_EOF:
                    latest = await _load_plan(state, plan_id)
                    if latest is None:
                        return
                    if latest.status in _PLAN_TERMINAL_STATUSES:
                        yield _plan_status_event(latest)
                        return
                    continue
                yield _log_event(data)
                continue

            now = time.monotonic()
            if now - last_status_check < _PLAN_STATUS_POLL_INTERVAL_SECONDS:
                continue
            last_status_check = now
            latest = await _load_plan(state, plan_id)
            if latest is None:
                return
            if latest.status in _PLAN_TERMINAL_STATUSES:
                yield _plan_status_event(latest)
                return
    finally:
        with suppress(Exception):
            await pubsub.unsubscribe(channel)
        with suppress(Exception):
            await pubsub.aclose()  # type: ignore[no-untyped-call]


def plan_event_stream_response(
    plan_id: UUID,
    state: ApiState,
) -> EventSourceResponse:
    """Build the SSE response for one planner plan with periodic heartbeats."""
    return EventSourceResponse(
        stream_plan_events(plan_id, state),
        ping=SSE_PING_INTERVAL_SECONDS,
    )
