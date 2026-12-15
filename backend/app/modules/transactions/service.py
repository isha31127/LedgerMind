from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import AppError, ResourceNotFoundError
from app.modules.accounts.repository import AccountRepository
from app.modules.audit.service import AuditService
from app.modules.categories.repository import CategoryRepository
from app.modules.transactions.repository import TransactionRepository
from app.modules.transactions.request_schema import (
    TransactionCreateRequest,
    TransactionFilterParams,
)
from app.modules.transactions.schema import TransactionResponse, TransactionUpdate
from app.schemas.pagination import PaginatedResponse, PaginationParams


class TransactionService:
    """Business logic, reference validation, and transaction control."""

    def __init__(
        self,
        repository: TransactionRepository | None = None,
        account_repository: AccountRepository | None = None,
        category_repository: CategoryRepository | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._repo = repository or TransactionRepository()
        self._account_repo = account_repository or AccountRepository()
        self._category_repo = category_repository or CategoryRepository()
        self._audit = audit_service or AuditService()

    def _validate_references(
        self,
        conn: Connection,
        user_id: UUID,
        *,
        account_id: UUID | None = None,
        statement_id: UUID | None = None,
        category_id: UUID | None = None,
    ) -> None:
        if account_id is not None:
            account = self._account_repo.get_by_id_and_user(
                conn, account_id, user_id
            )
            if account is None:
                raise ResourceNotFoundError("Account not found.")

        if statement_id is not None and not self._repo.statement_belongs_to_user(
            conn, statement_id, user_id
        ):
            raise ResourceNotFoundError("Statement not found.")

        if category_id is not None:
            category = self._category_repo.get_accessible_by_id(
                conn, category_id, user_id
            )
            if category is None:
                raise ResourceNotFoundError("Category not found.")

    def create_transaction(
        self,
        conn: Connection,
        user_id: UUID,
        payload: TransactionCreateRequest,
    ) -> TransactionResponse:
        """Create a transaction after validating user-owned/accessible references."""
        create_data = payload.to_create_schema(user_id)
        try:
            self._validate_references(
                conn,
                user_id,
                account_id=create_data.account_id,
                statement_id=create_data.statement_id,
                category_id=create_data.category_id,
            )
            row = self._repo.create(conn, create_data)
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="TRANSACTION_CREATED",
                resource_type="TRANSACTION",
                resource_id=row["id"],
                metadata={
                    "transaction_type": row["transaction_type"],
                    "source": row["source"],
                },
            )
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None
        return TransactionResponse.model_validate(row)

    def list_transactions(
        self,
        conn: Connection,
        user_id: UUID,
        filters: TransactionFilterParams,
        pagination: PaginationParams,
    ) -> PaginatedResponse[TransactionResponse]:
        """List paginated and filtered transactions owned by user_id."""
        filters.validate_date_range()
        try:
            rows, total = self._repo.list_by_user(
                conn,
                user_id,
                filters=filters,
                limit=pagination.limit,
                offset=pagination.offset,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        items = [TransactionResponse.model_validate(row) for row in rows]
        return PaginatedResponse.create(
            items=items,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )

    def get_transaction(
        self,
        conn: Connection,
        user_id: UUID,
        transaction_id: UUID,
    ) -> TransactionResponse:
        """Retrieve a single transaction owned by the authenticated user."""
        try:
            row = self._repo.get_by_id_and_user(conn, transaction_id, user_id)
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        if row is None:
            raise ResourceNotFoundError("Transaction not found.")
        return TransactionResponse.model_validate(row)

    def update_transaction(
        self,
        conn: Connection,
        user_id: UUID,
        transaction_id: UUID,
        payload: TransactionUpdate,
    ) -> TransactionResponse:
        """Partially update a transaction owned by the authenticated user."""
        updates = payload.model_dump(exclude_unset=True)
        try:
            existing = self._repo.get_by_id_and_user(
                conn, transaction_id, user_id
            )
            if existing is None:
                raise ResourceNotFoundError("Transaction not found.")
            if not updates:
                return TransactionResponse.model_validate(existing)

            self._validate_references(
                conn,
                user_id,
                account_id=updates.get("account_id"),
                statement_id=updates.get("statement_id"),
                category_id=updates.get("category_id"),
            )
            row = self._repo.update(conn, transaction_id, user_id, updates)
            if row is None:
                raise ResourceNotFoundError("Transaction not found.")
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="TRANSACTION_UPDATED",
                resource_type="TRANSACTION",
                resource_id=transaction_id,
                metadata={"updated_fields": sorted(updates.keys())},
            )
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None
        return TransactionResponse.model_validate(row)

    def delete_transaction(
        self,
        conn: Connection,
        user_id: UUID,
        transaction_id: UUID,
    ) -> None:
        """Delete a transaction owned by the authenticated user."""
        try:
            deleted = self._repo.delete(conn, transaction_id, user_id)
            if not deleted:
                raise ResourceNotFoundError("Transaction not found.")
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="TRANSACTION_DELETED",
                resource_type="TRANSACTION",
                resource_id=transaction_id,
            )
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None
