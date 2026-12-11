
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status
from psycopg import Connection

from app.db.connection import get_db_connection
from app.core.dependencies import get_current_user
from app.modules.auth.schema import UserResponse
from app.modules.budgets.schema import BudgetCreate, BudgetResponse, BudgetUpdate
from app.modules.budgets.service import BudgetService


router = APIRouter(
    prefix="/budgets",
    tags=["Budgets"],
)

budget_service = BudgetService()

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
    response_model=BudgetResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_budget(
    payload: BudgetCreate,
    conn: DbConnection,
    current_user: CurrentUser,
) -> BudgetResponse:
    """Create a budget for the authenticated user."""
    return budget_service.create_budget(
        conn,
        current_user.id,
        payload,
    )


@router.get(
    "",
    response_model=list[BudgetResponse],
    status_code=status.HTTP_200_OK,
)
def list_budgets(
    conn: DbConnection,
    current_user: CurrentUser,
) -> list[BudgetResponse]:
    """List budgets belonging to the authenticated user."""
    return budget_service.list_budgets(
        conn,
        current_user.id,
    )


@router.get(
    "/{budget_id}",
    response_model=BudgetResponse,
    status_code=status.HTTP_200_OK,
)
def get_budget(
    budget_id: UUID,
    conn: DbConnection,
    current_user: CurrentUser,
) -> BudgetResponse:
    """Retrieve a budget belonging to the authenticated user."""
    return budget_service.get_budget(
        conn,
        current_user.id,
        budget_id,
    )


@router.patch(
    "/{budget_id}",
    response_model=BudgetResponse,
    status_code=status.HTTP_200_OK,
)
def update_budget(
    budget_id: UUID,
    payload: BudgetUpdate,
    conn: DbConnection,
    current_user: CurrentUser,
) -> BudgetResponse:
    """Partially update a budget belonging to the authenticated user."""
    return budget_service.update_budget(
        conn,
        current_user.id,
        budget_id,
        payload,
    )


@router.delete(
    "/{budget_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_budget(
    budget_id: UUID,
    conn: DbConnection,
    current_user: CurrentUser,
) -> Response:
    """Delete a budget belonging to the authenticated user."""
    budget_service.delete_budget(
        conn,
        current_user.id,
        budget_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
