"""Unit tests for environment-driven application settings."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import Settings, get_settings


def test_settings_apply_local_defaults() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://kumido:kumido@localhost:5432/kumido",
        redis_url="redis://localhost:6379/0",
    )

    assert settings.app_env == "development"
    assert settings.log_level == "INFO"
    assert settings.configs_dir == Path("configs")
    assert settings.workspaces_root == Path("/workspaces")
    assert settings.max_concurrency == 2


def test_settings_normalize_log_level_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://kumido:kumido@db:5432/kumido")
    monkeypatch.setenv("REDIS_URL", "redis://cache:6379/0")
    monkeypatch.setenv("LOG_LEVEL", "debug")

    settings = Settings(_env_file=None)

    assert settings.log_level == "DEBUG"


def test_settings_reject_invalid_values() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            database_url="",
            redis_url="redis://localhost:6379/0",
            max_concurrency=0,
        )


def test_get_settings_caches_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://kumido:kumido@db:5432/kumido")
    monkeypatch.setenv("REDIS_URL", "redis://cache:6379/0")
    monkeypatch.setenv("MAX_CONCURRENCY", "4")
    get_settings.cache_clear()

    try:
        first = get_settings()
        second = get_settings()
    finally:
        get_settings.cache_clear()

    assert first is second
    assert first.max_concurrency == 4
