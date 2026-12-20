"""API tests for single-admin JWT cookie authentication."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from httpx2 import Response

from src.config import Settings, get_settings
from src.interfaces.api.main import app

ADMIN_EMAIL = "admin@kumido.local"
ADMIN_PASSWORD = "correct horse battery staple"
JWT_SECRET = "test-secret-that-is-at-least-32-characters"
COOKIE_NAME = "kumido_session"
OTHER_SECRET = "another-secret-that-is-at-least-32-chars"


def _build_settings(password_hash: str, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "database_url": "postgresql+asyncpg://kumido:kumido@localhost:5432/kumido",
        "redis_url": "redis://localhost:6379/0",
        "admin_email": ADMIN_EMAIL,
        "admin_password_hash": password_hash,
        "jwt_secret": JWT_SECRET,
        "auth_cookie_name": COOKIE_NAME,
        "auth_cookie_secure": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def _cookie_attributes(response: Response) -> dict[str, str]:
    header = response.headers["set-cookie"]
    parts = [part.strip() for part in header.split(";")]
    attributes: dict[str, str] = {"value": parts[0]}
    for part in parts[1:]:
        key, _, value = part.partition("=")
        attributes[key.lower()] = value
    return attributes


@pytest.fixture(scope="module")
def password_hash() -> str:
    return PasswordHasher().hash(ADMIN_PASSWORD)


@pytest.fixture
def settings(password_hash: str) -> Settings:
    return _build_settings(password_hash)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    app.dependency_overrides[get_settings] = lambda: settings
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        test_client.close()
        app.dependency_overrides.pop(get_settings, None)


def test_login_sets_httponly_lax_cookie(client: TestClient) -> None:
    response = client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )

    assert response.status_code == 200
    assert response.json() == {"email": ADMIN_EMAIL}
    attributes = _cookie_attributes(response)
    assert attributes["value"].startswith(f"{COOKIE_NAME}=")
    assert attributes["value"] != f"{COOKIE_NAME}="
    assert attributes["httponly"] == ""
    assert attributes["samesite"] == "lax"
    assert attributes["path"] == "/"
    assert "secure" not in attributes


def test_login_marks_cookie_secure_in_production(password_hash: str) -> None:
    production = _build_settings(
        password_hash,
        app_env="production",
        auth_cookie_secure=None,
    )
    app.dependency_overrides[get_settings] = lambda: production
    test_client = TestClient(app)
    try:
        response = test_client.post(
            "/api/auth/login",
            json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
        )
    finally:
        test_client.close()
        app.dependency_overrides.pop(get_settings, None)

    assert response.status_code == 200
    assert "secure" in _cookie_attributes(response)


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("wrong@kumido.local", ADMIN_PASSWORD),
        (ADMIN_EMAIL, "wrong password"),
        ("wrong@kumido.local", "wrong password"),
    ],
)
def test_login_rejects_invalid_credentials(
    client: TestClient,
    email: str,
    password: str,
) -> None:
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid credentials"}
    assert "set-cookie" not in response.headers


def test_me_requires_session_cookie(client: TestClient) -> None:
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_rejects_malformed_token(client: TestClient) -> None:
    client.cookies.set(COOKIE_NAME, "not-a-jwt", domain="testserver")

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_rejects_token_signed_with_other_secret(client: TestClient) -> None:
    token = jwt.encode(
        {
            "sub": ADMIN_EMAIL,
            "exp": datetime.now(UTC) + timedelta(minutes=5),
        },
        OTHER_SECRET,
        algorithm="HS256",
    )

    client.cookies.set(COOKIE_NAME, token, domain="testserver")

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_rejects_expired_token(client: TestClient) -> None:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": ADMIN_EMAIL,
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(minutes=1),
        },
        JWT_SECRET,
        algorithm="HS256",
    )

    client.cookies.set(COOKIE_NAME, token, domain="testserver")

    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_me_returns_admin_after_login(client: TestClient) -> None:
    login = client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert login.status_code == 200

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json() == {"email": ADMIN_EMAIL}


def test_logout_clears_session_cookie(client: TestClient) -> None:
    login = client.post(
        "/api/auth/login",
        json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD},
    )
    assert login.status_code == 200

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    attributes = _cookie_attributes(response)
    assert attributes["value"] == f'{COOKIE_NAME}=""'
    assert attributes["max-age"] == "0"
    assert attributes["httponly"] == ""
    assert attributes["samesite"] == "lax"
    assert attributes["path"] == "/"
    assert client.get("/api/auth/me").status_code == 401


def test_health_remains_public(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
