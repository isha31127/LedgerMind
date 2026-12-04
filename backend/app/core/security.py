from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from jwt import InvalidTokenError
from pwdlib import PasswordHash
from pwdlib.exceptions import UnknownHashError

from app.core.config import settings

_password_hasher = PasswordHash.recommended()
_DUMMY_HASH = _password_hasher.hash("ledgermind-dummy-password-for-timing")


class TokenValidationError(Exception):
    """Raised when a JWT access token is invalid, expired, or malformed."""


def hash_password(password: str) -> str:
    """Hash a plain-text password using Argon2id."""
    return _password_hasher.hash(password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plain-text password against a stored Argon2 password hash."""
    try:
        return _password_hasher.verify(plain_password, password_hash)
    except (UnknownHashError, ValueError, TypeError):
        return False


def dummy_verify_password(plain_password: str) -> None:
    """Perform a dummy password check to mitigate user-enumeration timing differences."""
    verify_password(plain_password, _DUMMY_HASH)


def get_access_token_expires_in_seconds() -> int:
    """Return the configured access token lifetime in seconds."""
    return settings.access_token_expire_minutes * 60


def create_access_token(
    subject: str | UUID,
    *,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a signed JWT access token for the given user subject."""
    now = datetime.now(UTC)
    lifetime = expires_delta or timedelta(
        minutes=settings.access_token_expire_minutes
    )
    payload = {
        "sub": str(subject),
        "iat": int(now.timestamp()),
        "exp": int((now + lifetime).timestamp()),
    }
    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> UUID:
    """Decode and validate a JWT access token and return the subject user UUID."""
    if not token or not token.strip():
        raise TokenValidationError("Could not validate credentials.")

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp"]},
        )
    except InvalidTokenError:
        raise TokenValidationError("Could not validate credentials.") from None

    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject.strip():
        raise TokenValidationError("Could not validate credentials.")

    try:
        return UUID(subject)
    except (TypeError, ValueError):
        raise TokenValidationError("Could not validate credentials.") from None
