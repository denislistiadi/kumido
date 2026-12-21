"""Unit tests for configurable API host and CORS middleware."""

from argon2 import PasswordHasher
from fastapi.testclient import TestClient

from src.config import Settings
from src.interfaces.api.main import create_app


def _production_settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="production",
        database_url="postgresql+asyncpg://kumido:strong@db:5432/kumido",
        redis_url="redis://redis:6379/0",
        admin_email="admin@kumido.example",
        admin_password_hash=PasswordHasher().hash("strong production admin password"),
        jwt_secret="nH8v2Qp5xR7tK1mZ9cW4yB6dF3gJ0sL2uA8eI5oP7qT9rV1xN",
        cors_origins=["https://kumido.example"],
        trusted_hosts=["kumido.example"],
    )


def test_trusted_host_middleware_rejects_unknown_host() -> None:
    app = create_app(_production_settings())

    allowed = TestClient(app, base_url="https://kumido.example").get("/health")
    rejected = TestClient(app, base_url="https://attacker.example").get("/health")

    assert allowed.status_code == 200
    assert rejected.status_code == 400


def test_cors_middleware_allows_configured_origin() -> None:
    app = create_app(_production_settings())

    response = TestClient(app, base_url="https://kumido.example").options(
        "/health",
        headers={
            "Origin": "https://kumido.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://kumido.example"
