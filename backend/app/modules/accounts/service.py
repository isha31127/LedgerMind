from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import AppError, ResourceNotFoundError
from app.modules.accounts.repository import AccountRepository
from app.modules.accounts.request_schema import AccountCreateRequest
from app.modules.accounts.schema import AccountResponse, AccountUpdate
from app.modules.audit.service import AuditService
from app.schemas.pagination import PaginatedResponse, PaginationParams


class AccountService:
    """Business logic and transaction boundaries for account operations."""

    def __init__(
        self,
        repository: AccountRepository | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._repo = repository or AccountRepository()
        self._audit = audit_service or AuditService()

    def create_account(
        self,
        conn: Connection,
        user_id: UUID,
        payload: AccountCreateRequest,
    ) -> AccountResponse:
        """Create an account owned by the authenticated user."""
        create_data = payload.to_create_schema(user_id)
        try:
            row = self._repo.create(conn, create_data)
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="ACCOUNT_CREATED",
                resource_type="ACCOUNT",
                resource_id=row["id"],
                metadata={"account_type": row["account_type"], "currency": row["currency"]},
            )
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None
        return AccountResponse.model_validate(row)

    def list_accounts(
        self,
        conn: Connection,
        user_id: UUID,
        pagination: PaginationParams,
    ) -> PaginatedResponse[AccountResponse]:
        """List paginated accounts owned by the authenticated user."""
        try:
            rows, total = self._repo.list_by_user(
                conn,
                user_id,
                limit=pagination.limit,
                offset=pagination.offset,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        items = [AccountResponse.model_validate(row) for row in rows]
        return PaginatedResponse.create(
            items=items,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )

    def get_account(
        self,
        conn: Connection,
        user_id: UUID,
        account_id: UUID,
    ) -> AccountResponse:
        """Retrieve a single account owned by the authenticated user."""
        try:
            row = self._repo.get_by_id_and_user(conn, account_id, user_id)
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        if row is None:
            raise ResourceNotFoundError("Account not found.")
        return AccountResponse.model_validate(row)

    def update_account(
        self,
        conn: Connection,
        user_id: UUID,
        account_id: UUID,
        payload: AccountUpdate,
    ) -> AccountResponse:
        """Partially update an account owned by the authenticated user."""
        updates = payload.model_dump(exclude_unset=True)
        try:
            existing = self._repo.get_by_id_and_user(conn, account_id, user_id)
            if existing is None:
                raise ResourceNotFoundError("Account not found.")
            if not updates:
                return AccountResponse.model_validate(existing)
            row = self._repo.update(conn, account_id, user_id, updates)
            if row is None:
                raise ResourceNotFoundError("Account not found.")
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="ACCOUNT_UPDATED",
                resource_type="ACCOUNT",
                resource_id=account_id,
                metadata={"updated_fields": sorted(updates.keys())},
            )
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None
        return AccountResponse.model_validate(row)

    def delete_account(
        self,
        conn: Connection,
        user_id: UUID,
        account_id: UUID,
    ) -> None:
        """Delete an account owned by the authenticated user."""
        try:
            deleted = self._repo.delete(conn, account_id, user_id)
            if not deleted:
                raise ResourceNotFoundError("Account not found.")
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="ACCOUNT_DELETED",
                resource_type="ACCOUNT",
                resource_id=account_id,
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
                    "Cannot delete account because existing records reference it."
                ),
            ) from None
