"""Unit tests for environment-driven application settings."""

from pathlib import Path

import pytest
from argon2 import PasswordHasher
from pydantic import ValidationError

from src.config import Settings, get_settings

AUTH_SETTINGS = {
    "admin_email": "admin@kumido.local",
    "admin_password_hash": "$argon2id$v=19$m=65536,t=3,p=4$c2FsdA$aGFzaA",
    "jwt_secret": "test-secret-with-at-least-32-characters",
}
_PRODUCTION_PASSWORD_HASH = PasswordHasher().hash("strong production admin password")
_DEFAULT_LOCAL_PASSWORD_HASH = PasswordHasher().hash("kumido-admin")
_STRONG_PRODUCTION_JWT_SECRET = (
    "nH8v2Qp5xR7tK1mZ9cW4yB6dF3gJ0sL2uA8eI5oP7qT9rV1xN"
)


def _production_settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "production",
        "database_url": "postgresql+asyncpg://kumido:strong@db:5432/kumido",
        "redis_url": "redis://redis:6379/0",
        "admin_email": "admin@kumido.example",
        "admin_password_hash": _PRODUCTION_PASSWORD_HASH,
        "jwt_secret": _STRONG_PRODUCTION_JWT_SECRET,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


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
    assert settings.projects_root == Path("/projects")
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


@pytest.mark.parametrize(
    "jwt_secret",
    [
        "dev-secret-change-me-in-production-32chars",
        "a" * 64,
    ],
)
def test_production_rejects_insecure_jwt_secrets(jwt_secret: str) -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET"):
        _production_settings(jwt_secret=jwt_secret)


def test_production_rejects_default_local_admin_password() -> None:
    with pytest.raises(ValidationError, match="ADMIN_PASSWORD_HASH"):
        _production_settings(admin_password_hash=_DEFAULT_LOCAL_PASSWORD_HASH)


@pytest.mark.parametrize(
    "overrides",
    [
        {"debug": True},
        {"log_level": "DEBUG"},
    ],
)
def test_production_rejects_enabled_debug(overrides: dict[str, object]) -> None:
    with pytest.raises(ValidationError, match="DEBUG"):
        _production_settings(**overrides)


def test_production_accepts_strong_secrets_and_secure_cookie_defaults() -> None:
    settings = _production_settings()

    assert settings.debug is False
    assert settings.cookie_secure is True
    assert settings.auth_cookie_samesite == "lax"


def test_development_allows_local_defaults_and_debug() -> None:
    settings = Settings(
        _env_file=None,
        debug=True,
        database_url="postgresql+asyncpg://kumido:kumido@localhost:5432/kumido",
        redis_url="redis://localhost:6379/0",
        **{
            **AUTH_SETTINGS,
            "admin_password_hash": _DEFAULT_LOCAL_PASSWORD_HASH,
            "jwt_secret": "dev-secret-change-me-in-production-32chars",
        },
    )

    assert settings.debug is True
    assert settings.cookie_secure is False


def test_settings_parse_cors_and_trusted_hosts_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://kumido:kumido@localhost:5432/kumido")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("CORS_ORIGINS", "https://kumido.example, http://localhost:5173")
    monkeypatch.setenv("TRUSTED_HOSTS", "kumido.example,localhost,127.0.0.1")
    for key, value in AUTH_SETTINGS.items():
        monkeypatch.setenv(key.upper(), value)

    settings = Settings(_env_file=None)

    assert settings.cors_origins == ["https://kumido.example", "http://localhost:5173"]
    assert settings.trusted_hosts == ["kumido.example", "localhost", "127.0.0.1"]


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
