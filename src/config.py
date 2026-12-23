"""Runtime configuration loaded from environment variables and the local .env file."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal, Self

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

DEFAULT_LOCAL_ADMIN_PASSWORD = "kumido-admin"
_INSECURE_JWT_SECRET_MARKERS = (
    "change-me",
    "changeme",
    "change_me",
    "replace-me",
    "replace_me",
    "dev-secret",
    "development-secret",
    "default-secret",
    "insecure",
    "not-a-secret",
    "example-secret",
    "your-secret",
    "your-jwt",
    "super-secret",
    "local-dev",
)
_MIN_JWT_SECRET_DISTINCT_CHARS = 8
_default_password_hasher = PasswordHasher()


def _is_insecure_jwt_secret(secret: str) -> bool:
    normalized = secret.strip().lower()
    if len(set(normalized)) < _MIN_JWT_SECRET_DISTINCT_CHARS:
        return True
    return any(marker in normalized for marker in _INSECURE_JWT_SECRET_MARKERS)


def _matches_default_local_admin_password(password_hash: str) -> bool:
    try:
        return _default_password_hasher.verify(password_hash, DEFAULT_LOCAL_ADMIN_PASSWORD)
    except (Argon2Error, ValueError):
        return False


class Settings(BaseSettings):
    """Settings shared by the API and worker processes."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    database_url: str = Field(min_length=1)
    redis_url: str = Field(min_length=1)
    configs_dir: Path = Path("configs")
    workspaces_root: Path = Path("/workspaces")
    projects_root: Path = Path("/projects")
    max_concurrency: int = Field(default=2, ge=1)

    admin_email: str = Field(min_length=3)
    admin_password_hash: str = Field(min_length=1)
    jwt_secret: str = Field(min_length=32)
    jwt_expire_minutes: int = Field(default=720, ge=1)
    auth_cookie_name: str = Field(default="kumido_session", min_length=1)
    auth_cookie_secure: bool | None = None
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_cookie_domain: str | None = None

    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    trusted_hosts: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["*"])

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

    @field_validator("auth_cookie_samesite", mode="before")
    @classmethod
    def _normalize_cookie_samesite(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("auth_cookie_domain", mode="before")
    @classmethod
    def _empty_cookie_domain_is_unset(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return value

    @field_validator("cors_origins", "trusted_hosts", mode="before")
    @classmethod
    def _parse_comma_separated_list(cls, value: object) -> object:
        if value is None:
            return []
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @model_validator(mode="after")
    def _enforce_production_hardening(self) -> Self:
        if self.app_env != "production":
            return self
        if self.debug or self.log_level == "DEBUG":
            raise ValueError("DEBUG must be disabled when APP_ENV=production")
        if _is_insecure_jwt_secret(self.jwt_secret):
            raise ValueError(
                "JWT_SECRET uses an insecure development/default value when APP_ENV=production"
            )
        if _matches_default_local_admin_password(self.admin_password_hash):
            raise ValueError(
                "ADMIN_PASSWORD_HASH must not use the default local admin password "
                "when APP_ENV=production"
            )
        return self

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
