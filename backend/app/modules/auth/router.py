from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from psycopg import Connection

from app.db.connection import get_db_connection
from app.modules.auth.schema import (
    LoginResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.modules.auth.service import (
    AuthDatabaseError,
    AuthService,
    DuplicateEmailError,
    InvalidCredentialsError,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def get_auth_service() -> AuthService:
    """Provide an AuthService instance for route handlers."""
    return AuthService()


def _extract_client_info(request: Request) -> tuple[str | None, str | None]:
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        client_ip = forwarded_for.split(",", 1)[0].strip()
    elif request.client:
        client_ip = request.client.host
    else:
        client_ip = None
    user_agent = request.headers.get("user-agent")
    return client_ip, user_agent


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    response_model=UserResponse,
    summary="Register a new user",
    description="Create a new user account with a securely hashed password.",
)
def register(
    request: Request,
    payload: UserRegisterRequest,
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> UserResponse:
    """Register a new user account."""
    client_ip, user_agent = _extract_client_info(request)
    try:
        return service.register_user(
            conn,
            payload,
            client_ip=client_ip,
            user_agent=user_agent,
        )
    except DuplicateEmailError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from None
    except AuthDatabaseError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from None


@router.post(
    "/login",
    status_code=status.HTTP_200_OK,
    response_model=LoginResponse,
    summary="Authenticate user",
    description="Verify email and password and issue a JWT access token.",
)
def login(
    request: Request,
    payload: UserLoginRequest,
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AuthService, Depends(get_auth_service)],
) -> LoginResponse:
    """Authenticate an existing user and return a bearer JWT access token."""
    client_ip, user_agent = _extract_client_info(request)
    try:
        return service.login_user(
            conn,
            payload,
            client_ip=client_ip,
            user_agent=user_agent,
        )
    except InvalidCredentialsError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    except AuthDatabaseError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from None
