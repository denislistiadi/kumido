"""Unit tests for environment-driven application settings."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import Settings, get_settings

AUTH_SETTINGS = {
    "admin_email": "admin@kumido.local",
    "admin_password_hash": "$argon2id$v=19$m=65536,t=3,p=4$c2FsdA$aGFzaA",
    "jwt_secret": "test-secret-with-at-least-32-characters",
}


def test_settings_apply_local_defaults() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+asyncpg://kumido:kumido@localhost:5432/kumido",
        redis_url="redis://localhost:6379/0",
        **AUTH_SETTINGS,
    )

    assert settings.app_env == "development"
    assert settings.log_level == "INFO"
    assert settings.configs_dir == Path("configs")
    assert settings.workspaces_root == Path("/workspaces")
    assert settings.max_concurrency == 2
    assert settings.jwt_expire_minutes == 720
    assert settings.auth_cookie_name == "kumido_session"
    assert settings.auth_cookie_secure is None
    assert settings.cookie_secure is False


def test_cookie_secure_defaults_to_true_in_production() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+asyncpg://kumido:kumido@db:5432/kumido",
        redis_url="redis://redis:6379/0",
        **AUTH_SETTINGS,
    )

    assert settings.auth_cookie_secure is None
    assert settings.cookie_secure is True


def test_cookie_secure_explicit_override_wins() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+asyncpg://kumido:kumido@db:5432/kumido",
        redis_url="redis://redis:6379/0",
        auth_cookie_secure=False,
        **AUTH_SETTINGS,
    )

    assert settings.cookie_secure is False


def test_settings_normalize_log_level_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://kumido:kumido@db:5432/kumido")
    monkeypatch.setenv("REDIS_URL", "redis://cache:6379/0")
    monkeypatch.setenv("LOG_LEVEL", "debug")
    for key, value in AUTH_SETTINGS.items():
        monkeypatch.setenv(key.upper(), value)

    settings = Settings(_env_file=None)

    assert settings.log_level == "DEBUG"


def test_settings_reject_invalid_values() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            database_url="",
            redis_url="redis://localhost:6379/0",
            max_concurrency=0,
            **AUTH_SETTINGS,
        )


def test_settings_reject_short_jwt_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            database_url="postgresql+asyncpg://kumido:kumido@localhost:5432/kumido",
            redis_url="redis://localhost:6379/0",
            **{**AUTH_SETTINGS, "jwt_secret": "too-short"},
        )


def test_settings_require_argon2id_password_hash() -> None:
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            database_url="postgresql+asyncpg://kumido:kumido@localhost:5432/kumido",
            redis_url="redis://localhost:6379/0",
            **{**AUTH_SETTINGS, "admin_password_hash": "plain-text-password"},
        )


def test_get_settings_caches_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://kumido:kumido@db:5432/kumido")
    monkeypatch.setenv("REDIS_URL", "redis://cache:6379/0")
    monkeypatch.setenv("MAX_CONCURRENCY", "4")
    for key, value in AUTH_SETTINGS.items():
        monkeypatch.setenv(key.upper(), value)
    get_settings.cache_clear()

    try:
        first = get_settings()
        second = get_settings()
    finally:
        get_settings.cache_clear()

    assert first is second
    assert first.max_concurrency == 4
