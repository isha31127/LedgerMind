from datetime import datetime
import re
from typing import Annotated
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

EMAIL_REGEX = re.compile(
    r"^[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+$"
)


def validate_and_normalize_email(value: str) -> str:
    """Validate email syntax, enforce VARCHAR(255), and normalize to lowercase."""
    normalized = value.strip().lower()
    if not normalized or len(normalized) > 255 or not EMAIL_REGEX.match(normalized):
        raise ValueError("Invalid email address.")
    return normalized


def validate_non_blank_password(value: str) -> str:
    """Reject whitespace-only passwords while preserving exact valid characters."""
    if not value.strip():
        raise ValueError("Password must not be blank.")
    return value


FullName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=100),
]
NormalizedEmail = Annotated[str, AfterValidator(validate_and_normalize_email)]
RegisterPassword = Annotated[
    str,
    Field(min_length=8, max_length=128),
    AfterValidator(validate_non_blank_password),
]
LoginPassword = Annotated[str, Field(min_length=1, max_length=128)]


class UserRegisterRequest(BaseModel):
    """Request payload for registering a new user account."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName
    email: NormalizedEmail
    password: RegisterPassword


class UserLoginRequest(BaseModel):
    """Request payload for authenticating an existing user."""

    model_config = ConfigDict(extra="forbid")

    email: NormalizedEmail
    password: LoginPassword


class UserResponse(BaseModel):
    """Public user representation excluding sensitive credential fields."""

    id: UUID
    full_name: str
    email: str
    created_at: datetime


class TokenResponse(BaseModel):
    """JWT bearer token response payload."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class LoginResponse(TokenResponse):
    """Response payload returned after successful user authentication."""

    user: UserResponse
