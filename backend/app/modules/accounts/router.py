from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from psycopg import Connection

from app.core.authorization import PermissionCode, require_permissions
from app.core.dependencies import get_current_user
from app.db.connection import get_db_connection
from app.modules.accounts.request_schema import AccountCreateRequest
from app.modules.accounts.schema import AccountResponse, AccountUpdate
from app.modules.accounts.service import AccountService
from app.modules.auth.schema import UserResponse
from app.schemas.pagination import PaginatedResponse, PaginationParams

router = APIRouter(prefix="/accounts", tags=["Accounts"])


def get_account_service() -> AccountService:
    """Provide an AccountService instance for route handlers."""
    return AccountService()


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=AccountResponse,
    dependencies=[Depends(require_permissions(PermissionCode.ACCOUNT_CREATE))],
    summary="Create an account",
    description="Create a new financial account owned by the authenticated user.",
)
def create_account(
    payload: AccountCreateRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AccountService, Depends(get_account_service)],
) -> AccountResponse:
    """Create a financial account for the authenticated user."""
    return service.create_account(conn, current_user.id, payload)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[AccountResponse],
    dependencies=[Depends(require_permissions(PermissionCode.ACCOUNT_READ))],
    summary="List accounts",
    description="Return a paginated list of accounts owned by the authenticated user.",
)
def list_accounts(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AccountService, Depends(get_account_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedResponse[AccountResponse]:
    """List accounts belonging to the authenticated user."""
    pagination = PaginationParams(page=page, page_size=page_size)
    return service.list_accounts(conn, current_user.id, pagination)


@router.get(
    "/{account_id}",
    status_code=status.HTTP_200_OK,
    response_model=AccountResponse,
    dependencies=[Depends(require_permissions(PermissionCode.ACCOUNT_READ))],
    summary="Get account by ID",
    description="Retrieve a specific account owned by the authenticated user.",
)
def get_account(
    account_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AccountService, Depends(get_account_service)],
) -> AccountResponse:
    """Retrieve a single account scoped to the authenticated user."""
    return service.get_account(conn, current_user.id, account_id)


@router.patch(
    "/{account_id}",
    status_code=status.HTTP_200_OK,
    response_model=AccountResponse,
    dependencies=[Depends(require_permissions(PermissionCode.ACCOUNT_UPDATE))],
    summary="Update account",
    description="Partially update permitted fields of an account owned by the user.",
)
def update_account(
    account_id: UUID,
    payload: AccountUpdate,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AccountService, Depends(get_account_service)],
) -> AccountResponse:
    """Partially update an account owned by the authenticated user."""
    return service.update_account(conn, current_user.id, account_id, payload)


@router.delete(
    "/{account_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permissions(PermissionCode.ACCOUNT_DELETE))],
    summary="Delete account",
    description="Delete an account owned by the authenticated user.",
)
def delete_account(
    account_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[AccountService, Depends(get_account_service)],
) -> Response:
    """Delete an account owned by the authenticated user."""
    service.delete_account(conn, current_user.id, account_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
