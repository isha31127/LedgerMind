from typing import Any
from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import (
    AppError,
    BusinessValidationError,
    ConflictError,
    ForbiddenOperationError,
    ResourceNotFoundError,
)
from app.modules.audit.service import AuditService
from app.modules.categories.repository import CategoryRepository
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.schema import CategoryResponse, CategoryUpdate
from app.schemas.enums import CategoryTransactionType
from app.schemas.pagination import PaginatedResponse, PaginationParams


class CategoryService:
    """Business logic and ownership enforcement for transaction categories."""

    def __init__(
        self,
        repository: CategoryRepository | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._repo = repository or CategoryRepository()
        self._audit = audit_service or AuditService()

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
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="CATEGORY_CREATED",
                resource_type="CATEGORY",
                resource_id=row["id"],
                metadata={"transaction_type": row["transaction_type"]},
            )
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
        *,
        transaction_type: CategoryTransactionType | None = None,
    ) -> PaginatedResponse[CategoryResponse]:
        """List shared system categories and the user's custom categories."""
        try:
            rows, total = self._repo.list_accessible(
                conn,
                user_id,
                limit=pagination.limit,
                offset=pagination.offset,
                transaction_type=transaction_type,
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
            new_type = updates.get("transaction_type")
            if (
                new_type is not None
                and new_type != existing["transaction_type"]
                and new_type != CategoryTransactionType.BOTH
                and self._repo.is_referenced(conn, category_id)
            ):
                raise ConflictError(
                    "A category that is in use can only change its type to 'both'."
                )
            row = self._repo.update(conn, category_id, user_id, updates)
            if row is None:
                raise ResourceNotFoundError("Category not found.")
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="CATEGORY_UPDATED",
                resource_type="CATEGORY",
                resource_id=category_id,
                metadata={"updated_fields": sorted(updates.keys())},
            )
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

    def _reassign(
        self,
        conn: Connection,
        user_id: UUID,
        source: dict[str, Any],
        target_id: UUID,
    ) -> None:
        source_id = source["id"]
        if target_id == source_id:
            raise BusinessValidationError(
                "reassign_to must be a different category."
            )
        target = self._repo.get_accessible_by_id(conn, target_id, user_id)
        if target is None:
            raise ResourceNotFoundError("Replacement category not found.")
        if target["transaction_type"] not in (
            source["transaction_type"],
            CategoryTransactionType.BOTH,
        ):
            raise BusinessValidationError(
                "Replacement category must have the same type or be 'both'."
            )
        if self._repo.has_budget_conflict(conn, user_id, source_id, target_id):
            raise ConflictError(
                "Both categories have a budget for the same period. "
                "Delete one of the budgets first."
            )
        self._repo.reassign_references(conn, user_id, source_id, target_id)

    def delete_category(
        self,
        conn: Connection,
        user_id: UUID,
        category_id: UUID,
        reassign_to: UUID | None = None,
    ) -> None:
        """Delete a custom category, optionally moving its records first.

        Reassignment and deletion share one transaction. Without reassign_to,
        the foreign keys reject deletion of a category that is in use.
        """
        try:
            category = self._require_owned_custom_category(
                conn, category_id, user_id
            )
            if reassign_to is not None:
                self._reassign(conn, user_id, category, reassign_to)
            deleted = self._repo.delete(conn, category_id, user_id)
            if not deleted:
                raise ResourceNotFoundError("Category not found.")
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="CATEGORY_DELETED",
                resource_type="CATEGORY",
                resource_id=category_id,
                metadata={"reassigned": reassign_to is not None},
            )
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail=(
                    "Category is in use. Pass reassign_to=<category_id> "
                    "to move its records before deleting."
                ),
            ) from None