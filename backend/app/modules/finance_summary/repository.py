
from datetime import date
from typing import Any
from uuid import UUID

from psycopg import Connection

from app.modules.transactions.repository import TransactionRepository


class FinancialSummaryRepository:
    """Coordinate data retrieval for consolidated financial summaries."""

    def __init__(
        self,
        transaction_repository: TransactionRepository | None = None,
    ) -> None:
        self._transaction_repo = (
            transaction_repository or TransactionRepository()
        )

    def get_income_and_expenses(
        self,
        conn: Connection,
        user_id: UUID,
        start_date: date,
        end_date: date,
    ) -> dict[str, Any]:
        """Retrieve income and expense totals."""
        return self._transaction_repo.get_income_and_expenses(
            conn,
            user_id,
            start_date,
            end_date,
        )

    def get_category_wise_spending(
        self,
        conn: Connection,
        user_id: UUID,
        start_date: date,
        end_date: date,
    ) -> list[dict[str, Any]]:
        """Retrieve category-wise debit spending."""
        return self._transaction_repo.get_category_wise_spending(
            conn,
            user_id,
            start_date,
            end_date,
        )
