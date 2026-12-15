
import logging
from datetime import date
from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import (
    AppError,
    BusinessValidationError,
    ConflictError,
    ResourceNotFoundError,
)
from app.modules.audit.service import AuditService
from app.modules.budgets.repository import BudgetRepository
from app.modules.budgets.schema import (
    BudgetCreate,
    BudgetResponse,
    BudgetUpdate,
)

logger = logging.getLogger(__name__)


class BudgetService:
    """Business logic and transaction boundaries for budget operations."""

    def __init__(
        self,
        repository: BudgetRepository | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._repo = repository or BudgetRepository()
        self._audit = audit_service or AuditService()

    @staticmethod
    def _validate_date_range(
        start_date: date,
        end_date: date | None,
    ) -> None:
        """Ensure the budget end date is not before its start date."""
        if end_date is not None and end_date < start_date:
            raise BusinessValidationError(
                "Budget end date cannot be earlier than start date."
            )

    def create_budget(
        self,
        conn: Connection,
        user_id: UUID,
        payload: BudgetCreate,
    ) -> BudgetResponse:
        """Validate and create a budget."""
        try:
            if not self._repo.validate_category(
                conn, payload.category_id, user_id
            ):
                raise BusinessValidationError(
                    "Invalid or ineligible budget category."
                )

            self._validate_date_range(
                payload.start_date,
                payload.end_date,
            )

            self._repo.lock_duplicate_key(
                conn,
                user_id,
                payload.category_id,
                payload.period,
                payload.start_date,
                payload.end_date,
            )

            duplicate = self._repo.get_duplicate(
                conn,
                user_id,
                payload.category_id,
                payload.period,
                payload.start_date,
                payload.end_date,
            )

            if duplicate is not None:
                raise ConflictError(
                    "An identical budget already exists."
                )

            row = self._repo.create(conn, user_id, payload)
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="BUDGET_CREATED",
                resource_type="BUDGET",
                resource_id=row["id"],
                metadata={"period": row["period"]},
            )
            conn.commit()

        except AppError:
            conn.rollback()
            raise

        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="Budget conflicts with existing records.",
            ) from None

        return BudgetResponse.model_validate(row)

    def list_budgets(
        self,
        conn: Connection,
        user_id: UUID,
    ) -> list[BudgetResponse]:
        """List all budgets belonging to the authenticated user."""
        try:
            rows = self._repo.list_by_user(conn, user_id)
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None

        return [
            BudgetResponse.model_validate(row)
            for row in rows
        ]

    def get_budget(
        self,
        conn: Connection,
        user_id: UUID,
        budget_id: UUID,
    ) -> BudgetResponse:
        """Retrieve a budget owned by the authenticated user."""
        try:
            row = self._repo.get_by_id_and_user(
                conn,
                budget_id,
                user_id,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None

        if row is None:
            raise ResourceNotFoundError("Budget not found.")

        return BudgetResponse.model_validate(row)

    def update_budget(
        self,
        conn: Connection,
        user_id: UUID,
        budget_id: UUID,
        payload: BudgetUpdate,
    ) -> BudgetResponse:
        """Partially update a budget after validating its final state."""
        updates = payload.model_dump(exclude_unset=True)

        try:
            existing = self._repo.get_by_id_and_user(
                conn,
                budget_id,
                user_id,
            )

            if existing is None:
                raise ResourceNotFoundError("Budget not found.")

            if not updates:
                raise BusinessValidationError(
                    "At least one field must be provided for an update."
                )

            # Merge incoming fields with the existing database record.
            final_category_id = updates.get(
                "category_id", existing["category_id"]
            )
            final_period = updates.get(
                "period", existing["period"]
            )
            final_start_date = updates.get(
                "start_date", existing["start_date"]
            )
            final_end_date = updates.get(
                "end_date", existing["end_date"]
            )

            self._validate_date_range(
                final_start_date,
                final_end_date,
            )

            if not self._repo.validate_category(
                conn,
                final_category_id,
                user_id,
            ):
                raise BusinessValidationError(
                    "Invalid or ineligible budget category."
                )

            # Serialize updates for the resulting duplicate key.
            self._repo.lock_duplicate_key(
                conn,
                user_id,
                final_category_id,
                final_period,
                final_start_date,
                final_end_date,
            )

            duplicate = self._repo.get_duplicate(
                conn,
                user_id,
                final_category_id,
                final_period,
                final_start_date,
                final_end_date,
                exclude_budget_id=budget_id,
            )

            if duplicate is not None:
                raise ConflictError(
                    "An identical budget already exists."
                )

            row = self._repo.update(
                conn,
                budget_id,
                user_id,
                updates,
            )

            if row is None:
                raise ResourceNotFoundError("Budget not found.")

            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="BUDGET_UPDATED",
                resource_type="BUDGET",
                resource_id=budget_id,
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
                conflict_detail="Budget conflicts with existing records.",
            ) from None

        return BudgetResponse.model_validate(row)

    def delete_budget(
        self,
        conn: Connection,
        user_id: UUID,
        budget_id: UUID,
    ) -> None:
        """Delete a budget belonging to the authenticated user."""
        try:
            deleted = self._repo.delete(
                conn,
                budget_id,
                user_id,
            )

            if not deleted:
                raise ResourceNotFoundError("Budget not found.")

            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="BUDGET_DELETED",
                resource_type="BUDGET",
                resource_id=budget_id,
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
                    "Cannot delete budget because existing records reference it."
                ),
            ) from None
