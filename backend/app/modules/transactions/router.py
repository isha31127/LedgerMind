from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from psycopg import Connection

from app.core.authorization import PermissionCode, require_permissions
from app.core.dependencies import get_current_user
from app.db.connection import get_db_connection
from app.modules.auth.schema import UserResponse
from app.modules.transactions.request_schema import (
    TransactionCreateRequest,
    TransactionFilterParams,
)
from app.modules.transactions.schema import TransactionResponse, TransactionUpdate
from app.modules.transactions.service import TransactionService
from app.schemas.enums import TransactionType
from app.schemas.pagination import PaginatedResponse, PaginationParams

router = APIRouter(prefix="/transactions", tags=["Transactions"])


def get_transaction_service() -> TransactionService:
    """Provide a TransactionService instance for route handlers."""
    return TransactionService()


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=TransactionResponse,
    dependencies=[Depends(require_permissions(PermissionCode.TRANSACTION_CREATE))],
    summary="Create a transaction",
    description="Record a new transaction for an account owned by the user.",
)
def create_transaction(
    payload: TransactionCreateRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> TransactionResponse:
    """Create a financial transaction for the authenticated user."""
    return service.create_transaction(conn, current_user.id, payload)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[TransactionResponse],
    dependencies=[Depends(require_permissions(PermissionCode.TRANSACTION_READ))],
    summary="List transactions",
    description=(
        "Return a paginated and optionally filtered list of transactions "
        "belonging to the authenticated user."
    ),
)
def list_transactions(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[TransactionService, Depends(get_transaction_service)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    account_id: UUID | None = Query(default=None),
    category_id: UUID | None = Query(default=None),
    transaction_type: TransactionType | None = Query(default=None),
    start_date: datetime | None = Query(default=None),
    end_date: datetime | None = Query(default=None),
) -> PaginatedResponse[TransactionResponse]:
    """List paginated and filtered transactions for the authenticated user."""
    filters = TransactionFilterParams(
        account_id=account_id,
        category_id=category_id,
        transaction_type=transaction_type,
        start_date=start_date,
        end_date=end_date,
    )
    pagination = PaginationParams(page=page, page_size=page_size)
    return service.list_transactions(conn, current_user.id, filters, pagination)


@router.get(
    "/{transaction_id}",
    status_code=status.HTTP_200_OK,
    response_model=TransactionResponse,
    dependencies=[Depends(require_permissions(PermissionCode.TRANSACTION_READ))],
    summary="Get transaction by ID",
    description="Retrieve a specific transaction belonging to the authenticated user.",
)
def get_transaction(
    transaction_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> TransactionResponse:
    """Retrieve a single transaction scoped to the authenticated user."""
    return service.get_transaction(conn, current_user.id, transaction_id)


@router.patch(
    "/{transaction_id}",
    status_code=status.HTTP_200_OK,
    response_model=TransactionResponse,
    dependencies=[Depends(require_permissions(PermissionCode.TRANSACTION_UPDATE))],
    summary="Update transaction",
    description="Partially update a transaction belonging to the authenticated user.",
)
def update_transaction(
    transaction_id: UUID,
    payload: TransactionUpdate,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> TransactionResponse:
    """Partially update a transaction owned by the authenticated user."""
    return service.update_transaction(
        conn, current_user.id, transaction_id, payload
    )


@router.delete(
    "/{transaction_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_permissions(PermissionCode.TRANSACTION_DELETE))],
    summary="Delete transaction",
    description="Delete a transaction belonging to the authenticated user.",
)
def delete_transaction(
    transaction_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[TransactionService, Depends(get_transaction_service)],
) -> Response:
    """Delete a transaction owned by the authenticated user."""
    service.delete_transaction(conn, current_user.id, transaction_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
