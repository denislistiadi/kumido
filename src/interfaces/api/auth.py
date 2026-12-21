"""Single-admin login, logout, session probe, and the reusable admin guard."""

import hmac
from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from src.config import Settings, get_settings
from src.infrastructure.auth import (
    create_access_token,
    decode_access_token,
    verify_admin_credentials,
)

router = APIRouter()


class LoginRequest(BaseModel):
    """Credentials submitted by the single admin account."""

    email: str = Field(min_length=1)
    password: str = Field(min_length=1)


class AdminResponse(BaseModel):
    """Minimal admin identity exposed to the browser."""

    email: str


@dataclass(frozen=True, slots=True)
class AdminUser:
    """Authenticated principal returned by the admin guard."""

    email: str


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Not authenticated",
    )


async def require_admin(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminUser:
    """Reject requests without a valid admin session cookie."""
    token = request.cookies.get(settings.auth_cookie_name)
    if token is None:
        raise _unauthorized()

    email = decode_access_token(token, secret=settings.jwt_secret)
    if email is None:
        raise _unauthorized()

    if not hmac.compare_digest(
        email.encode("utf-8"),
        settings.admin_email.encode("utf-8"),
    ):
        raise _unauthorized()
    return AdminUser(email=email)


@router.post("/login", response_model=AdminResponse)
async def login(
    payload: LoginRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> AdminResponse:
    """Validate the admin credentials and start an HttpOnly cookie session."""
    credentials_valid = verify_admin_credentials(
        payload.email,
        payload.password,
        admin_email=settings.admin_email,
        admin_password_hash=settings.admin_password_hash,
    )
    if not credentials_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    token = create_access_token(
        settings.admin_email,
        secret=settings.jwt_secret,
        expire_minutes=settings.jwt_expire_minutes,
    )
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=token,
        max_age=settings.jwt_expire_minutes * 60,
        path="/",
        domain=settings.auth_cookie_domain,
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
    )
    return AdminResponse(email=settings.admin_email)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Expire the session cookie; safe to call without an active session."""
    response.delete_cookie(
        key=settings.auth_cookie_name,
        path="/",
        domain=settings.auth_cookie_domain,
        secure=settings.cookie_secure,
        httponly=True,
        samesite=settings.auth_cookie_samesite,
    )


@router.get("/me", response_model=AdminResponse)
async def me(admin: Annotated[AdminUser, Depends(require_admin)]) -> AdminResponse:
    """Return the current admin identity or fail with 401."""
    return AdminResponse(email=admin.email)
