"""Integration test fixtures backed by a dedicated PostgreSQL test database."""

import asyncio
import os
import re
from collections.abc import AsyncIterator
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from src.config import get_settings
from src.infrastructure.db.models import Base
from src.infrastructure.db.session import build_engine, build_session_factory

ROOT = Path(__file__).resolve().parents[2]


def _with_database(url: str, database: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path=f"/{database}"))


def _test_database_name(url: str) -> str:
    base_name = urlsplit(url).path.lstrip("/")
    if not re.fullmatch(r"[A-Za-z0-9_]+", base_name):
        raise RuntimeError(f"Unsupported database name in DATABASE_URL: {base_name!r}")
    return f"{base_name}_test"


def _asyncpg_dsn(url: str) -> str:
    prefix = "postgresql+asyncpg://"
    if not url.startswith(prefix):
        raise RuntimeError("DATABASE_URL must use the postgresql+asyncpg driver")
    return "postgresql://" + url[len(prefix) :]


async def _recreate_database(base_url: str, database: str) -> None:
    admin_dsn = _asyncpg_dsn(_with_database(base_url, "postgres"))
    connection = await asyncpg.connect(admin_dsn)
    try:
        await connection.execute(
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = $1 AND pid <> pg_backend_pid()",
            database,
        )
        await connection.execute(f'DROP DATABASE IF EXISTS "{database}"')
        await connection.execute(f'CREATE DATABASE "{database}"')
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def test_database_url() -> str:
    base_url = get_settings().database_url
    database = _test_database_name(base_url)
    try:
        asyncio.run(_recreate_database(base_url, database))
    except OSError as exc:
        pytest.skip(f"PostgreSQL is unavailable for integration tests: {exc}")
    url = _with_database(base_url, database)

    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    get_settings.cache_clear()
    try:
        config = Config(str(ROOT / "alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "migrations"))
        command.upgrade(config, "head")
    finally:
        if previous is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = previous
        get_settings.cache_clear()

    return url


@pytest.fixture
async def db_engine(test_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = build_engine(test_database_url)
    table_names = ", ".join(f'"{table.name}"' for table in reversed(Base.metadata.sorted_tables))
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f"TRUNCATE TABLE {table_names} CASCADE"))
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
def session_factory(db_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return build_session_factory(db_engine)


@pytest.fixture
async def session(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session
