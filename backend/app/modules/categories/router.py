from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from psycopg import Connection

from app.core.dependencies import get_current_user
from app.db.connection import get_db_connection
from app.modules.auth.schema import UserResponse
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.schema import CategoryResponse, CategoryUpdate
from app.modules.categories.service import CategoryService
from app.schemas.enums import CategoryTransactionType
from app.schemas.pagination import PaginatedResponse, PaginationParams

router = APIRouter(prefix="/categories", tags=["Categories"])


def get_category_service() -> CategoryService:
    """Provide a CategoryService instance for route handlers."""
    return CategoryService()


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=CategoryResponse,
    summary="Create a custom category",
    description="Create a custom transaction category owned by the authenticated user.",
)
def create_category(
    payload: CategoryCreateRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> CategoryResponse:
    """Create a custom category for the authenticated user."""
    return service.create_category(conn, current_user.id, payload)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[CategoryResponse],
    summary="List accessible categories",
    description=(
        "Return a paginated list of shared system categories and custom "
        "categories owned by the authenticated user."
    ),
)
def list_categories(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[CategoryService, Depends(get_category_service)],
    transaction_type: CategoryTransactionType | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedResponse[CategoryResponse]:
    """List shared system categories and the user's custom categories."""
    pagination = PaginationParams(page=page, page_size=page_size)
    return service.list_categories(
        conn,
        current_user.id,
        pagination,
        transaction_type=transaction_type,
    )


@router.get(
    "/{category_id}",
    status_code=status.HTTP_200_OK,
    response_model=CategoryResponse,
    summary="Get category by ID",
    description="Retrieve a shared system category or user-owned custom category.",
)
def get_category(
    category_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> CategoryResponse:
    """Retrieve a category accessible to the authenticated user."""
    return service.get_category(conn, current_user.id, category_id)


@router.patch(
    "/{category_id}",
    status_code=status.HTTP_200_OK,
    response_model=CategoryResponse,
    summary="Update custom category",
    description="Partially update a custom category owned by the authenticated user.",
)
def update_category(
    category_id: UUID,
    payload: CategoryUpdate,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[CategoryService, Depends(get_category_service)],
) -> CategoryResponse:
    """Partially update a user-owned custom category."""
    return service.update_category(conn, current_user.id, category_id, payload)


@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete custom category",
    description=(
        "Delete a custom category owned by the authenticated user. If it is "
        "in use, pass reassign_to to move its records first."
    ),
)
def delete_category(
    category_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[CategoryService, Depends(get_category_service)],
    reassign_to: UUID | None = Query(default=None),
) -> Response:
    """Delete a user-owned custom category."""
    service.delete_category(conn, current_user.id, category_id, reassign_to)
    return Response(status_code=status.HTTP_204_NO_CONTENT)