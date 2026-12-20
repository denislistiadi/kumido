"""Runtime configuration loaded from environment variables and the local .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Settings shared by the API and worker processes."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    database_url: str = Field(min_length=1)
    redis_url: str = Field(min_length=1)
    configs_dir: Path = Path("configs")
    workspaces_root: Path = Path("/workspaces")
    max_concurrency: int = Field(default=2, ge=1)

    admin_email: str = Field(min_length=3)
    admin_password_hash: str = Field(min_length=1)
    jwt_secret: str = Field(min_length=32)
    jwt_expire_minutes: int = Field(default=720, ge=1)
    auth_cookie_name: str = Field(default="kumido_session", min_length=1)
    auth_cookie_secure: bool | None = None

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: object) -> object:
        if isinstance(value, str):
            return value.upper()
        return value

    @field_validator("admin_email")
    @classmethod
    def _normalize_admin_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized:
            raise ValueError("ADMIN_EMAIL must be an email address")
        return normalized

    @field_validator("admin_password_hash")
    @classmethod
    def _require_argon2id_hash(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized.startswith("$argon2id$"):
            raise ValueError("ADMIN_PASSWORD_HASH must be an Argon2id hash")
        return normalized

    @field_validator("auth_cookie_secure", mode="before")
    @classmethod
    def _empty_cookie_secure_is_unset(cls, value: object) -> object:
        if value is None or value == "":
            return None
        return value

    @property
    def cookie_secure(self) -> bool:
        """Resolve the cookie Secure flag, defaulting to true only in production."""
        if self.auth_cookie_secure is not None:
            return self.auth_cookie_secure
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached process-wide settings instance."""
    # Required fields are supplied by environment variables or .env at runtime.
    return Settings()  # type: ignore[call-arg]
