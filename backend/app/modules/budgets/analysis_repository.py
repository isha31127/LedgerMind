from datetime import date
from typing import Any
from uuid import UUID

from psycopg import Connection

from app.core.db_helpers import fetch_all_dicts


class BudgetAnalysisRepository:
    """Read-only SQL queries for budget utilization analysis."""

    def get_budget_records_for_analysis(
        self,
        conn: Connection,
        user_id: UUID,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]]:
        """Fetch budgets whose active date ranges overlap the analysis range."""
        return fetch_all_dicts(
            conn,
            """
            SELECT
                b.id,
                b.user_id,
                b.category_id,
                c.name AS category_name,
                b.limit_amount,
                b.period,
                b.start_date,
                b.end_date
            FROM budgets AS b
            INNER JOIN transaction_categories AS c
                ON c.id = b.category_id
            WHERE b.user_id = %s
              AND b.start_date <= %s
              AND (b.end_date IS NULL OR b.end_date >= %s)
            ORDER BY b.category_id, b.start_date
            """,
            (user_id, end_date, start_date),
        )

    def get_category_spending_for_analysis(
        self,
        conn: Connection,
        user_id: UUID,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]]:
        """Fetch actual debit spending grouped by category."""
        return fetch_all_dicts(
            conn,
            """
            SELECT
                t.category_id,
                c.name AS category_name,
                SUM(t.amount) AS actual_spending
            FROM transactions AS t
            INNER JOIN transaction_categories AS c
                ON c.id = t.category_id
            WHERE t.user_id = %s
              AND t.transaction_type = 'debit'
              AND t.category_id IS NOT NULL
              AND t.transaction_date >= %s
              AND t.transaction_date < (%s::date + INTERVAL '1 day')
            GROUP BY t.category_id, c.name
            ORDER BY c.name
            """,
            (user_id, start_date, end_date),
        )