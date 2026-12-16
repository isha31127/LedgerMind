
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from psycopg import Connection

from app.core.authorization import PermissionCode, require_permissions
from app.core.dependencies import get_current_user
from app.db.connection import get_db_connection
from app.modules.auth.schema import UserResponse
from app.modules.recurring_transactions.schema import (
    RecurringTransactionCreate,
    RecurringTransactionResponse,
    RecurringTransactionUpdate,
)
from app.modules.recurring_transactions.service import (
    RecurringTransactionService,
)

router = APIRouter(
    prefix="/recurring-transactions",
    tags=["Recurring Transactions"],
)

recurring_transaction_service = RecurringTransactionService()

DbConnection = Annotated[
    Connection,
    Depends(get_db_connection),
]

CurrentUser = Annotated[
    UserResponse,
    Depends(get_current_user),
]

@router.post(
    "",
    response_model=RecurringTransactionResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(require_permissions(PermissionCode.RECURRING_CREATE))
    ],
)
def create_recurring_transaction(
    payload: RecurringTransactionCreate,
    conn: DbConnection,
    current_user: CurrentUser,
) -> RecurringTransactionResponse:
    return recurring_transaction_service.create_recurring_transaction(
        conn,
        current_user.id,
        payload,
    )

@router.get(
    "",
    response_model=list[RecurringTransactionResponse],
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_permissions(PermissionCode.RECURRING_READ))
    ],
)
def list_recurring_transactions(
    conn: DbConnection,
    current_user: CurrentUser,
) -> list[RecurringTransactionResponse]:
    return recurring_transaction_service.list_recurring_transactions(
        conn,
        current_user.id,
    )

@router.get(
    "/{recurring_id}",
    response_model=RecurringTransactionResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_permissions(PermissionCode.RECURRING_READ))
    ],
)
def get_recurring_transaction(
    recurring_id: UUID,
    conn: DbConnection,
    current_user: CurrentUser,
) -> RecurringTransactionResponse:
    return recurring_transaction_service.get_recurring_transaction(
        conn,
        current_user.id,
        recurring_id,
    )

@router.patch(
    "/{recurring_id}",
    response_model=RecurringTransactionResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_permissions(PermissionCode.RECURRING_UPDATE))
    ],
)
def update_recurring_transaction(
    recurring_id: UUID,
    payload: RecurringTransactionUpdate,
    conn: DbConnection,
    current_user: CurrentUser,
) -> RecurringTransactionResponse:
    return recurring_transaction_service.update_recurring_transaction(
        conn,
        current_user.id,
        recurring_id,
        payload,
    )

@router.delete(
    "/{recurring_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(require_permissions(PermissionCode.RECURRING_DELETE))
    ],
)
def delete_recurring_transaction(
    recurring_id: UUID,
    conn: DbConnection,
    current_user: CurrentUser,
) -> Response:
    recurring_transaction_service.delete_recurring_transaction(
        conn,
        current_user.id,
        recurring_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)