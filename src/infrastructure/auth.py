"""Password verification and JWT helpers for the single-admin session."""

import hmac
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

_JWT_ALGORITHM = "HS256"
_password_hasher = PasswordHasher()


def verify_admin_credentials(
    email: str,
    password: str,
    *,
    admin_email: str,
    admin_password_hash: str,
) -> bool:
    """Check both credentials while always paying the Argon2 verification cost."""
    password_valid = _verify_password(password, admin_password_hash)
    email_valid = hmac.compare_digest(
        email.strip().lower().encode("utf-8"),
        admin_email.strip().lower().encode("utf-8"),
    )
    return password_valid and email_valid


def _verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except Argon2Error:
        return False


def create_access_token(email: str, *, secret: str, expire_minutes: int) -> str:
    """Issue a short-lived HS256 token carrying the admin email as subject."""
    now = datetime.now(UTC)
    payload = {
        "sub": email,
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
    }
    return jwt.encode(payload, secret, algorithm=_JWT_ALGORITHM)


def decode_access_token(token: str, *, secret: str) -> str | None:
    """Return the token subject, or None when the token is invalid or expired."""
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[_JWT_ALGORITHM],
            options={"require": ["exp", "sub"]},
        )
    except jwt.PyJWTError:
        return None

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        return None
    return subject
