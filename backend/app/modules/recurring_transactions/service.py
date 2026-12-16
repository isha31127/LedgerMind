import calendar
from datetime import date, timedelta
import logging
from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import (
    AppError,
    BusinessValidationError,
    ResourceNotFoundError,
)
from app.modules.audit.service import AuditService
from app.modules.recurring_transactions.repository import (
    RecurringTransactionRepository,
)
from app.modules.recurring_transactions.schema import (
    RecurringTransactionCreate,
    RecurringTransactionResponse,
    RecurringTransactionUpdate,
)

logger = logging.getLogger(__name__)


class RecurringTransactionService:
    """Business logic and transaction management for recurring transactions."""

    def __init__(
        self,
        repository: RecurringTransactionRepository | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._repo = repository or RecurringTransactionRepository()
        self._audit = audit_service or AuditService()

    @staticmethod
    def _validate_dates(
        start_date: date,
        end_date: date | None,
        next_expected_date: date | None,
    ) -> None:
        if end_date is not None and end_date < start_date:
            raise BusinessValidationError(
                "End date cannot be earlier than start date."
            )

        if next_expected_date is not None:
            if next_expected_date < start_date:
                raise BusinessValidationError(
                    "Next expected date cannot be earlier than start date."
                )

            if end_date is not None and next_expected_date > end_date:
                raise BusinessValidationError(
                    "Next expected date cannot be later than end date."
                )

    @staticmethod
    def calculate_next_expected_date(
        current_date: date,
        frequency: str,
    ) -> date:
        """Calculate the next recurrence date with month-end clamping."""

        if frequency == "weekly":
            return current_date + timedelta(days=7)

        months_to_add = {
            "monthly": 1,
            "quarterly": 3,
            "yearly": 12,
        }.get(frequency)

        if months_to_add is None:
            raise BusinessValidationError(
                "Unsupported recurring transaction frequency."
            )

        month_index = current_date.month - 1 + months_to_add
        year = current_date.year + month_index // 12
        month = month_index % 12 + 1

        last_day = calendar.monthrange(year, month)[1]
        day = min(current_date.day, last_day)

        return date(year, month, day)

    def create_recurring_transaction(
        self,
        conn: Connection,
        user_id: UUID,
        payload: RecurringTransactionCreate,
    ) -> RecurringTransactionResponse:
        try:
            if not self._repo.validate_account(
                conn, payload.account_id, user_id
            ):
                raise BusinessValidationError(
                    "Invalid account or account does not belong to the user."
                )

            if not self._repo.validate_category(
                conn, payload.category_id, user_id
            ):
                raise BusinessValidationError(
                    "Invalid or inaccessible transaction category."
                )

            self._validate_dates(
                payload.start_date,
                payload.end_date,
                payload.next_expected_date,
            )

            row = self._repo.create(conn, user_id, payload)

            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="RECURRING_TRANSACTION_CREATED",
                resource_type="RECURRING_TRANSACTION",
                resource_id=row["id"],
                metadata={"frequency": row["frequency"]},
            )

            conn.commit()

        except AppError:
            conn.rollback()
            raise

        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="Recurring transaction conflicts with existing records.",
            ) from None

        return RecurringTransactionResponse.model_validate(row)

    def list_recurring_transactions(
        self,
        conn: Connection,
        user_id: UUID,
    ) -> list[RecurringTransactionResponse]:
        try:
            rows = self._repo.list_by_user(conn, user_id)
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None

        return [
            RecurringTransactionResponse.model_validate(row)
            for row in rows
        ]

    def get_recurring_transaction(
        self,
        conn: Connection,
        user_id: UUID,
        recurring_id: UUID,
    ) -> RecurringTransactionResponse:
        try:
            row = self._repo.get_by_id_and_user(
                conn,
                recurring_id,
                user_id,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None

        if row is None:
            raise ResourceNotFoundError(
                "Recurring transaction not found."
            )

        return RecurringTransactionResponse.model_validate(row)

    def update_recurring_transaction(
        self,
        conn: Connection,
        user_id: UUID,
        recurring_id: UUID,
        payload: RecurringTransactionUpdate,
    ) -> RecurringTransactionResponse:
        updates = payload.model_dump(exclude_unset=True)

        try:
            existing = self._repo.get_by_id_and_user(
                conn,
                recurring_id,
                user_id,
            )

            if existing is None:
                raise ResourceNotFoundError(
                    "Recurring transaction not found."
                )

            if not updates:
                raise BusinessValidationError(
                    "At least one field must be provided for an update."
                )

            final_account_id = updates.get(
                "account_id", existing["account_id"]
            )
            final_category_id = updates.get(
                "category_id", existing["category_id"]
            )
            final_start_date = updates.get(
                "start_date", existing["start_date"]
            )
            final_end_date = updates.get(
                "end_date", existing["end_date"]
            )
            final_next_date = updates.get(
                "next_expected_date", existing["next_expected_date"]
            )

            self._validate_dates(
                final_start_date,
                final_end_date,
                final_next_date,
            )

            if not self._repo.validate_account(
                conn, final_account_id, user_id
            ):
                raise BusinessValidationError(
                    "Invalid account or account does not belong to the user."
                )

            if not self._repo.validate_category(
                conn, final_category_id, user_id
            ):
                raise BusinessValidationError(
                    "Invalid or inaccessible transaction category."
                )

            row = self._repo.update(
                conn,
                recurring_id,
                user_id,
                updates,
            )

            if row is None:
                raise ResourceNotFoundError(
                    "Recurring transaction not found."
                )

            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="RECURRING_TRANSACTION_UPDATED",
                resource_type="RECURRING_TRANSACTION",
                resource_id=recurring_id,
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
                conflict_detail="Recurring transaction conflicts with existing records.",
            ) from None

        return RecurringTransactionResponse.model_validate(row)

    def delete_recurring_transaction(
        self,
        conn: Connection,
        user_id: UUID,
        recurring_id: UUID,
    ) -> None:
        try:
            deleted = self._repo.delete(
                conn,
                recurring_id,
                user_id,
            )

            if not deleted:
                raise ResourceNotFoundError(
                    "Recurring transaction not found."
                )

            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="RECURRING_TRANSACTION_DELETED",
                resource_type="RECURRING_TRANSACTION",
                resource_id=recurring_id,
            )

            conn.commit()

        except AppError:
            conn.rollback()
            raise

        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(
                exc,
                conflict_detail="Unable to delete recurring transaction.",
            ) from None
