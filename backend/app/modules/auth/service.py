import logging

import psycopg
from psycopg import Connection, errors

from app.core.security import (
    TokenValidationError,
    create_access_token,
    decode_access_token,
    dummy_verify_password,
    get_access_token_expires_in_seconds,
    hash_password,
    verify_password,
)
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schema import (
    LoginResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)

logger = logging.getLogger(__name__)


class AuthServiceError(Exception):
    """Base error for authentication business rules."""


class DuplicateEmailError(AuthServiceError):
    """Raised when attempting to register with an already-registered email."""


class InvalidCredentialsError(AuthServiceError):
    """Raised when login email or password verification fails."""


class AuthDatabaseError(AuthServiceError):
    """Raised when an unexpected database error occurs during authentication."""


class AuthService:
    """Authentication business logic decoupled from HTTP transport."""

    def __init__(self, repository: AuthRepository | None = None) -> None:
        self._repo = repository or AuthRepository()

    def register_user(
        self,
        conn: Connection,
        payload: UserRegisterRequest,
    ) -> UserResponse:
        """Validate uniqueness, hash password, and create a new user account."""
        try:
            existing = self._repo.get_user_by_email(conn, payload.email)
            if existing is not None:
                raise DuplicateEmailError(
                    "An account with this email already exists."
                )

            password_hash = hash_password(payload.password)
            created_row = self._repo.create_user(
                conn,
                full_name=payload.full_name,
                email=payload.email,
                password_hash=password_hash,
            )
            self._repo.assign_role(conn, created_row["id"], "USER")
            conn.commit()
        except DuplicateEmailError:
            conn.rollback()
            raise
        except errors.UniqueViolation:
            conn.rollback()
            raise DuplicateEmailError(
                "An account with this email already exists."
            ) from None
        except psycopg.Error as exc:
            conn.rollback()
            logger.error(
                "Database failure during user registration (%s).",
                type(exc).__name__,
            )
            raise AuthDatabaseError(
                "Unable to complete registration."
            ) from None

        return UserResponse.model_validate(created_row)

    def login_user(
        self,
        conn: Connection,
        payload: UserLoginRequest,
    ) -> LoginResponse:
        """Verify user credentials and issue a signed JWT access token."""
        try:
            user_row = self._repo.get_user_by_email(conn, payload.email)
        except psycopg.Error as exc:
            logger.error(
                "Database failure during user login (%s).",
                type(exc).__name__,
            )
            raise AuthDatabaseError("Unable to complete login.") from None

        if user_row is None:
            dummy_verify_password(payload.password)
            raise InvalidCredentialsError("Invalid email or password.")

        if not verify_password(payload.password, user_row["password_hash"]):
            raise InvalidCredentialsError("Invalid email or password.")

        access_token = create_access_token(user_row["id"])
        user = UserResponse(
            id=user_row["id"],
            full_name=user_row["full_name"],
            email=user_row["email"],
            created_at=user_row["created_at"],
        )
        return LoginResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=get_access_token_expires_in_seconds(),
            user=user,
        )

    def get_authenticated_user(
        self,
        conn: Connection,
        token: str,
    ) -> UserResponse:
        """Validate a JWT access token and return the corresponding user record."""
        try:
            user_id = decode_access_token(token)
        except TokenValidationError:
            raise InvalidCredentialsError("Could not validate credentials.") from None

        try:
            user_row = self._repo.get_user_by_id(conn, user_id)
        except psycopg.Error as exc:
            logger.error(
                "Database failure during token user lookup (%s).",
                type(exc).__name__,
            )
            raise AuthDatabaseError(
                "Unable to validate user credentials."
            ) from None

        if user_row is None:
            raise InvalidCredentialsError("Could not validate credentials.")

        return UserResponse.model_validate(user_row)
