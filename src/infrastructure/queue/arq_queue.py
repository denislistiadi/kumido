"""ARQ-backed job queue and Redis Pub/Sub channel helpers."""

from uuid import UUID

from arq.connections import ArqRedis, RedisSettings, create_pool

LOG_CHANNEL_PREFIX = "kumido:logs:"
PLAN_LOG_CHANNEL_PREFIX = "kumido:plan_logs:"
CONTROL_CHANNEL_PREFIX = "kumido:control:"
LOG_STREAM_EOF = "__kumido_stream_eof__"


def log_channel(run_id: UUID) -> str:
    """Return the Redis Pub/Sub channel carrying live log lines for a run."""
    return f"{LOG_CHANNEL_PREFIX}{run_id}"


def plan_log_channel(plan_id: UUID) -> str:
    """Return the Redis Pub/Sub channel carrying live planner log lines."""
    return f"{PLAN_LOG_CHANNEL_PREFIX}{plan_id}"


def control_channel(run_id: UUID) -> str:
    """Return the Redis Pub/Sub channel carrying cancellation signals for a run."""
    return f"{CONTROL_CHANNEL_PREFIX}{run_id}"


def redis_settings_from_url(redis_url: str) -> RedisSettings:
    """Parse a Redis URL, preferring IPv4 for localhost on dual-stack hosts."""
    settings = RedisSettings.from_dsn(redis_url)
    if settings.host == "localhost":
        settings.host = "127.0.0.1"
    return settings


class ArqJobQueue:
    """Implement the domain `JobQueue` port on top of ARQ and Redis."""

    def __init__(self, redis: ArqRedis) -> None:
        self._redis = redis

    @classmethod
    async def connect(cls, redis_url: str) -> "ArqJobQueue":
        """Create a connected ARQ Redis pool for enqueueing and control signals."""
        redis = await create_pool(redis_settings_from_url(redis_url))
        return cls(redis)

    async def enqueue_agent_run(self, card_id: UUID, role_id: str) -> None:
        await self._redis.enqueue_job("execute_agent_run", str(card_id), role_id)

    async def enqueue_planner_run(self, plan_id: UUID) -> None:
        await self._redis.enqueue_job("run_planner", str(plan_id))

    async def request_cancel(self, run_id: UUID) -> None:
        await self._redis.publish(control_channel(run_id), "cancel")

    async def enqueue_worktree_cleanup(
        self,
        card_id: UUID,
        *,
        keep_branch: bool = False,
    ) -> None:
        await self._redis.enqueue_job(
            "cleanup_card_worktree",
            str(card_id),
            keep_branch,
        )

    async def aclose(self) -> None:
        """Close the underlying Redis connection pool."""
        await self._redis.aclose()
