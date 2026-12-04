from typing import Any
from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenOperationError,
    ResourceNotFoundError,
)
from app.modules.categories.repository import CategoryRepository
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.schema import CategoryResponse, CategoryUpdate
from app.schemas.pagination import PaginatedResponse, PaginationParams


class CategoryService:
    """Business logic and ownership enforcement for transaction categories."""

    def __init__(self, repository: CategoryRepository | None = None) -> None:
        self._repo = repository or CategoryRepository()

    def _require_owned_custom_category(
        self,
        conn: Connection,
        category_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any]:
        row = self._repo.get_by_id(conn, category_id)
        if row is None:
            raise ResourceNotFoundError("Category not found.")
        if row["is_system"]:
            raise ForbiddenOperationError(
                "System categories cannot be modified or deleted."
            )
        if row["user_id"] != user_id:
            raise ResourceNotFoundError("Category not found.")
        return row

    def create_category(
        self,
        conn: Connection,
        user_id: UUID,
        payload: CategoryCreateRequest,
    ) -> CategoryResponse:
        """Create a custom category owned by the authenticated user."""
        create_data = payload.to_create_schema(user_id)
        try:
            if self._repo.exists_user_category_name(
                conn, user_id, create_data.name
            ):
                raise ConflictError("A category with this name already exists.")
            row = self._repo.create(conn, create_data)
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="A category with this name already exists.",
            ) from None
        return CategoryResponse.model_validate(row)

    def list_categories(
        self,
        conn: Connection,
        user_id: UUID,
        pagination: PaginationParams,
    ) -> PaginatedResponse[CategoryResponse]:
        """List shared system categories and the user's custom categories."""
        try:
            rows, total = self._repo.list_accessible(
                conn,
                user_id,
                limit=pagination.limit,
                offset=pagination.offset,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        items = [CategoryResponse.model_validate(row) for row in rows]
        return PaginatedResponse.create(
            items=items,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )

    def get_category(
        self,
        conn: Connection,
        user_id: UUID,
        category_id: UUID,
    ) -> CategoryResponse:
        """Retrieve a system category or a custom category owned by user_id."""
        try:
            row = self._repo.get_accessible_by_id(conn, category_id, user_id)
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        if row is None:
            raise ResourceNotFoundError("Category not found.")
        return CategoryResponse.model_validate(row)

    def update_category(
        self,
        conn: Connection,
        user_id: UUID,
        category_id: UUID,
        payload: CategoryUpdate,
    ) -> CategoryResponse:
        """Partially update a user-owned custom category."""
        updates = payload.model_dump(exclude_unset=True)
        try:
            existing = self._require_owned_custom_category(
                conn, category_id, user_id
            )
            if not updates:
                return CategoryResponse.model_validate(existing)
            if "name" in updates and self._repo.exists_user_category_name(
                conn,
                user_id,
                updates["name"],
                exclude_id=category_id,
            ):
                raise ConflictError("A category with this name already exists.")
            row = self._repo.update(conn, category_id, user_id, updates)
            if row is None:
                raise ResourceNotFoundError("Category not found.")
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="A category with this name already exists.",
            ) from None
        return CategoryResponse.model_validate(row)

    def delete_category(
        self,
        conn: Connection,
        user_id: UUID,
        category_id: UUID,
    ) -> None:
        """Delete a user-owned custom category safely."""
        try:
            self._require_owned_custom_category(conn, category_id, user_id)
            deleted = self._repo.delete(conn, category_id, user_id)
            if not deleted:
                raise ResourceNotFoundError("Category not found.")
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail=(
                    "Cannot delete category because existing records reference it."
                ),
            ) from None
