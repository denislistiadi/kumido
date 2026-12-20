"""Minimal worker entrypoint used until the ARQ worker is implemented."""

import asyncio
import signal

import structlog

from src.config import get_settings
from src.logging import configure_logging


async def _wait_for_shutdown() -> None:
    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)
    await stop_event.wait()


def main() -> None:
    """Validate configuration, configure logging, and wait for shutdown."""
    settings = get_settings()
    configure_logging(settings.log_level)
    logger = structlog.get_logger("kumido.worker")
    logger.info("worker.placeholder_started", app_env=settings.app_env)
    try:
        asyncio.run(_wait_for_shutdown())
    finally:
        logger.info("worker.placeholder_stopped")


if __name__ == "__main__":
    main()
