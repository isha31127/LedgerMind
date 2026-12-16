
from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection, sql

from app.core.db_helpers import (
    build_update_parts,
    execute_delete,
    fetch_all_dicts,
    fetch_one_dict,
)
from app.modules.recurring_transactions.schema import (
    RecurringTransactionCreate,
)


RECURRING_TRANSACTION_COLUMNS = (
    "id, user_id, account_id, category_id, merchant, amount, "
    "frequency, start_date, end_date, next_expected_date, "
    "status, detection_method, created_at"
)

UPDATABLE_RECURRING_TRANSACTION_COLUMNS = frozenset(
    {
        "account_id",
        "category_id",
        "merchant",
        "amount",
        "frequency",
        "start_date",
        "end_date",
        "next_expected_date",
        "status",
    }
)


class RecurringTransactionRepository:
    """Raw Psycopg SQL repository for recurring transactions."""

    def validate_account(
        self,
        conn: Connection,
        account_id: UUID | None,
        user_id: UUID,
    ) -> bool:
        """Check whether an optional account belongs to the user."""
        if account_id is None:
            return True

        row = fetch_one_dict(
            conn,
            """
            SELECT id
            FROM accounts
            WHERE id = %s AND user_id = %s
            """,
            (account_id, user_id),
        )
        return row is not None

    def validate_category(
        self,
        conn: Connection,
        category_id: UUID | None,
        user_id: UUID,
    ) -> bool:
        """Check whether an optional category is accessible to the user."""
        if category_id is None:
            return True

        row = fetch_one_dict(
            conn,
            """
            SELECT id
            FROM transaction_categories
            WHERE id = %s
              AND (
                    user_id = %s
                    OR (user_id IS NULL AND is_system = TRUE)
              )
            LIMIT 1
            """,
            (category_id, user_id),
        )
        return row is not None

    def create(
        self,
        conn: Connection,
        user_id: UUID,
        data: RecurringTransactionCreate,
    ) -> dict[str, Any]:
        """Insert a recurring transaction and return the created record."""
        row = fetch_one_dict(
            conn,
            f"""
            INSERT INTO recurring_transactions (
                id,
                user_id,
                account_id,
                category_id,
                merchant,
                amount,
                frequency,
                start_date,
                end_date,
                next_expected_date,
                status,
                detection_method
            )
            VALUES (
                %s, %s, %s, %s, %s, %s,
                %s, %s, %s, %s, %s, %s
            )
            RETURNING {RECURRING_TRANSACTION_COLUMNS}
            """,
            (
                uuid4(),
                user_id,
                data.account_id,
                data.category_id,
                data.merchant,
                data.amount,
                data.frequency,
                data.start_date,
                data.end_date,
                data.next_expected_date,
                "active",
                "manual",
            ),
        )

        assert row is not None
        return row

    def get_by_id_and_user(
        self,
        conn: Connection,
        recurring_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch a recurring transaction belonging to the specified user."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {RECURRING_TRANSACTION_COLUMNS}
            FROM recurring_transactions
            WHERE id = %s AND user_id = %s
            """,
            (recurring_id, user_id),
        )

    def list_by_user(
        self,
        conn: Connection,
        user_id: UUID,
    ) -> list[dict[str, Any]]:
        """Fetch all recurring transactions belonging to a user."""
        return fetch_all_dicts(
            conn,
            f"""
            SELECT {RECURRING_TRANSACTION_COLUMNS}
            FROM recurring_transactions
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (user_id,),
        )

    def update(
        self,
        conn: Connection,
        recurring_id: UUID,
        user_id: UUID,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Partially update a recurring transaction owned by the user."""
        assignments, values = build_update_parts(
            updates,
            UPDATABLE_RECURRING_TRANSACTION_COLUMNS,
        )

        if not assignments:
            return self.get_by_id_and_user(
                conn,
                recurring_id,
                user_id,
            )

        query = sql.SQL(
            "UPDATE recurring_transactions SET {fields} "
            "WHERE id = %s AND user_id = %s "
            "RETURNING " + RECURRING_TRANSACTION_COLUMNS
        ).format(
            fields=sql.SQL(", ").join(assignments)
        )

        return fetch_one_dict(
            conn,
            query,
            (*values, recurring_id, user_id),
        )

    def delete(
        self,
        conn: Connection,
        recurring_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete a recurring transaction owned by the user."""
        return execute_delete(
            conn,
            """
            DELETE FROM recurring_transactions
            WHERE id = %s AND user_id = %s
            """,
            (recurring_id, user_id),
        )
