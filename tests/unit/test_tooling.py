"""Checks that the async test tooling is wired correctly."""

import asyncio


async def test_pytest_asyncio_runs_async_tests_in_auto_mode() -> None:
    result = await asyncio.to_thread(lambda: "ready")

    assert result == "ready"
