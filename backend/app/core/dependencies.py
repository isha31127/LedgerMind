
import logging
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, OAuth2PasswordBearer
from psycopg import Connection
from psycopg_pool import ConnectionPool

from app.db.connection import connection_pool, get_db_connection
from app.modules.auth.schema import UserResponse
from app.modules.auth.service import (
    AuthDatabaseError,
    AuthService,
    InvalidCredentialsError,
)

logger = logging.getLogger(__name__)

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/api/v1/auth/login"
)


bearer_scheme = HTTPBearer(auto_error=False)


def get_db_pool() -> ConnectionPool:
    """Return the shared database connection pool."""
    return connection_pool


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
    conn: Annotated[Connection, Depends(get_db_connection)],
) -> UserResponse:
    """Validate the access token and return the authenticated user."""
    service = AuthService()

    try:
        return service.get_authenticated_user(conn, token)

    except InvalidCredentialsError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None

    except AuthDatabaseError:
        logger.error("Unable to retrieve authenticated user.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected internal error occurred.",
        ) from None


__all__ = [
    "get_current_user",
    "get_db_connection",
    "get_db_pool",
]
