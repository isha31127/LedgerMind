
from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection, sql

from app.core.db_helpers import (
    build_update_parts,
    execute_delete,
    fetch_all_dicts,
    fetch_one_dict,
)
from app.modules.budgets.schema import BudgetCreate


BUDGET_COLUMNS = (
    "id, user_id, category_id, limit_amount, period, "
    "start_date, end_date, alert_threshold, created_at"
)

UPDATABLE_BUDGET_COLUMNS = frozenset(
    {
        "category_id",
        "limit_amount",
        "period",
        "start_date",
        "end_date",
        "alert_threshold",
    }
)


class BudgetRepository:
    """Raw Psycopg SQL repository for the budgets table."""

    def validate_category(
        self,
        conn: Connection,
        category_id: UUID,
        user_id: UUID,
    ) -> bool:
        """
        Check whether a category is available to this user
        and is eligible for debit budgets.
        """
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
              AND transaction_type IN ('debit', 'both')
            LIMIT 1
            """,
            (category_id, user_id),
        )
        return row is not None

    def lock_duplicate_key(
        self,
        conn: Connection,
        user_id: UUID,
        category_id: UUID,
        period: str,
        start_date: Any,
        end_date: Any,
    ) -> None:
        """
        Serialize operations for the same duplicate-budget key.

        The lock is transaction-scoped and is released automatically
        when the caller commits or rolls back.
        """
        lock_key = (
            f"{user_id}:{category_id}:{period}:"
            f"{start_date}:{end_date}"
        )

        fetch_one_dict(
            conn,
            "SELECT pg_advisory_xact_lock(hashtext(%s)) AS locked",
            (lock_key,),
        )

    def get_duplicate(
        self,
        conn: Connection,
        user_id: UUID,
        category_id: UUID,
        period: str,
        start_date: Any,
        end_date: Any,
        *,
        exclude_budget_id: UUID | None = None,
    ) -> dict[str, Any] | None:
        """Find an exact duplicate budget, optionally excluding one record."""
        query = f"""
            SELECT {BUDGET_COLUMNS}
            FROM budgets
            WHERE user_id = %s
              AND category_id = %s
              AND period = %s
              AND start_date = %s
              AND end_date IS NOT DISTINCT FROM %s
        """

        params: tuple[Any, ...] = (
            user_id,
            category_id,
            period,
            start_date,
            end_date,
        )

        if exclude_budget_id is not None:
            query += " AND id <> %s"
            params += (exclude_budget_id,)

        query += " LIMIT 1"

        return fetch_one_dict(conn, query, params)

    def create(
        self,
        conn: Connection,
        user_id: UUID,
        data: BudgetCreate,
    ) -> dict[str, Any]:
        """Insert a budget and return the created record."""
        row = fetch_one_dict(
            conn,
            f"""
            INSERT INTO budgets (
                id,
                user_id,
                category_id,
                limit_amount,
                period,
                start_date,
                end_date,
                alert_threshold
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING {BUDGET_COLUMNS}
            """,
            (
                uuid4(),
                user_id,
                data.category_id,
                data.limit_amount,
                data.period,
                data.start_date,
                data.end_date,
                data.alert_threshold,
            ),
        )

        assert row is not None
        return row

    def get_by_id_and_user(
        self,
        conn: Connection,
        budget_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch a budget belonging to the specified user."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {BUDGET_COLUMNS}
            FROM budgets
            WHERE id = %s AND user_id = %s
            """,
            (budget_id, user_id),
        )

    def list_by_user(
        self,
        conn: Connection,
        user_id: UUID,
    ) -> list[dict[str, Any]]:
        """Fetch all budgets belonging to a user."""
        return fetch_all_dicts(
            conn,
            f"""
            SELECT {BUDGET_COLUMNS}
            FROM budgets
            WHERE user_id = %s
            ORDER BY created_at DESC
            """,
            (user_id,),
        )

    def update(
        self,
        conn: Connection,
        budget_id: UUID,
        user_id: UUID,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Partially update a user's budget."""
        assignments, values = build_update_parts(
            updates,
            UPDATABLE_BUDGET_COLUMNS,
        )

        if not assignments:
            return self.get_by_id_and_user(conn, budget_id, user_id)

        query = sql.SQL(
            "UPDATE budgets SET {fields} "
            "WHERE id = %s AND user_id = %s "
            "RETURNING " + BUDGET_COLUMNS
        ).format(
            fields=sql.SQL(", ").join(assignments)
        )

        return fetch_one_dict(
            conn,
            query,
            (*values, budget_id, user_id),
        )

    def delete(
        self,
        conn: Connection,
        budget_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete a budget belonging to the specified user."""
        return execute_delete(
            conn,
            """
            DELETE FROM budgets
            WHERE id = %s AND user_id = %s
            """,
            (budget_id, user_id),
        )
