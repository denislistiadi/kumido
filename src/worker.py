"""ARQ worker entrypoint for executing delegated Kumido agent runs."""

import asyncio

import structlog

from src.config import Settings, get_settings
from src.infrastructure.queue.worker import build_worker, build_worker_dependencies
from src.logging import configure_logging


async def run_worker(settings: Settings) -> None:
    """Build and run the ARQ worker until a shutdown signal arrives."""
    logger = structlog.get_logger("kumido.worker")
    deps = build_worker_dependencies(settings)
    worker = build_worker(deps)
    logger.info(
        "worker.booting",
        app_env=settings.app_env,
        max_concurrency=settings.max_concurrency,
    )
    try:
        await worker.async_run()
    except asyncio.CancelledError:
        pass
    finally:
        await worker.close()


def main() -> None:
    """Validate configuration, configure logging, and start the ARQ worker."""
    settings = get_settings()
    configure_logging(settings.log_level)
    asyncio.run(run_worker(settings))


if __name__ == "__main__":
    main()
