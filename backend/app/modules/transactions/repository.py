from typing import Any
from uuid import UUID, uuid4
from datetime import date
from decimal import Decimal

from psycopg import Connection, sql

from app.schemas.enums import TransactionType
from app.core.db_helpers import (
    build_update_parts,
    execute_delete,
    fetch_all_dicts,
    fetch_count,
    fetch_one_dict,
    normalize_sql_value,
)
from app.modules.transactions.request_schema import TransactionFilterParams
from app.modules.transactions.schema import TransactionCreate

TRANSACTION_COLUMNS = (
    "id, user_id, account_id, statement_id, category_id, amount, "
    "transaction_type, merchant, description, transaction_date, source, created_at"
)
UPDATABLE_TRANSACTION_COLUMNS = frozenset(
    {
        "account_id",
        "statement_id",
        "category_id",
        "amount",
        "transaction_type",
        "merchant",
        "description",
        "transaction_date",
        "source",
    }
)


class TransactionRepository:
    """Raw Psycopg SQL repository for the transactions table."""

    def create(self, conn: Connection, data: TransactionCreate) -> dict[str, Any]:
        """Insert a new transaction row and return the created record."""
        row = fetch_one_dict(
            conn,
            f"""
            INSERT INTO transactions (
                id,
                user_id,
                account_id,
                statement_id,
                category_id,
                amount,
                transaction_type,
                merchant,
                description,
                transaction_date,
                source
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING {TRANSACTION_COLUMNS}
            """,
            (
                uuid4(),
                data.user_id,
                data.account_id,
                data.statement_id,
                data.category_id,
                data.amount,
                data.transaction_type,
                data.merchant,
                data.description,
                data.transaction_date,
                data.source,
            ),
        )
        assert row is not None
        return row

    def statement_belongs_to_user(
        self,
        conn: Connection,
        statement_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Verify that statement_id exists in statement_uploads and belongs to user_id."""
        row = fetch_one_dict(
            conn,
            "SELECT id FROM statement_uploads WHERE id = %s AND user_id = %s",
            (statement_id, user_id),
        )
        return row is not None
    
    
    def duplicate_exists(
        self,
        conn: Connection,
        *,
        user_id: UUID,
        account_id: UUID,
        transaction_date: date,
        amount: Decimal,
        transaction_type: TransactionType,
        description: str,
    ) -> bool:
        """Check whether an equivalent transaction already exists."""

        row = fetch_one_dict(
            conn,
            """
            SELECT id
            FROM transactions
            WHERE user_id = %s
              AND account_id = %s
              AND transaction_date::date = %s
              AND amount = %s
              AND transaction_type = %s
              AND regexp_replace(
                    lower(trim(coalesce(description, merchant, ''))),
                    '\\s+',
                    ' ',
                    'g'
                  ) = regexp_replace(
                    lower(trim(%s)),
                    '\\s+',
                    ' ',
                    'g'
                  )
            LIMIT 1
            """,
            (
                user_id,
                account_id,
                transaction_date,
                amount,
                transaction_type,
                description,
            ),
        )

        return row is not None


    def _build_filter_clause(
        self,
        user_id: UUID,
        filters: TransactionFilterParams,
    ) -> tuple[sql.Composable, list[Any]]:
        conditions: list[sql.Composable] = [sql.SQL("user_id = %s")]
        params: list[Any] = [user_id]

        filter_specs: tuple[tuple[str, str, Any], ...] = (
            ("account_id", "=", filters.account_id),
            ("category_id", "=", filters.category_id),
            ("transaction_type", "=", filters.transaction_type),
            ("transaction_date", ">=", filters.start_date),
            ("transaction_date", "<=", filters.end_date),
        )
        for column, operator, value in filter_specs:
            if value is not None:
                conditions.append(
                    sql.SQL("{} " + operator + " %s").format(
                        sql.Identifier(column)
                    )
                )
                params.append(normalize_sql_value(value))

        return sql.SQL(" AND ").join(conditions), params

    def list_by_user(
        self,
        conn: Connection,
        user_id: UUID,
        *,
        filters: TransactionFilterParams,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Fetch paginated, filtered transactions owned by user_id."""
        where_clause, params = self._build_filter_clause(user_id, filters)
        count_query = sql.SQL(
            "SELECT COUNT(*) AS total FROM transactions WHERE {where}"
        ).format(where=where_clause)
        total = fetch_count(conn, count_query, params)

        list_query = sql.SQL(
            "SELECT "
            + TRANSACTION_COLUMNS
            + " FROM transactions WHERE {where} "
            "ORDER BY transaction_date DESC, created_at DESC "
            "LIMIT %s OFFSET %s"
        ).format(where=where_clause)
        rows = fetch_all_dicts(conn, list_query, [*params, limit, offset])
        return rows, total

    def get_by_id_and_user(
        self,
        conn: Connection,
        transaction_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch a single transaction scoped to user_id."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {TRANSACTION_COLUMNS}
            FROM transactions
            WHERE id = %s AND user_id = %s
            """,
            (transaction_id, user_id),
        )

    def update(
        self,
        conn: Connection,
        transaction_id: UUID,
        user_id: UUID,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Partially update a transaction owned by user_id."""
        assignments, values = build_update_parts(
            updates, UPDATABLE_TRANSACTION_COLUMNS
        )
        query = sql.SQL(
            "UPDATE transactions SET {fields} WHERE id = %s AND user_id = %s "
            "RETURNING " + TRANSACTION_COLUMNS
        ).format(fields=sql.SQL(", ").join(assignments))
        return fetch_one_dict(conn, query, (*values, transaction_id, user_id))

    def delete(
        self,
        conn: Connection,
        transaction_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete a transaction owned by user_id."""
        return execute_delete(
            conn,
            "DELETE FROM transactions WHERE id = %s AND user_id = %s",
            (transaction_id, user_id),
        )
        
    def count_by_statement(
        self,
        conn: Connection,
        statement_id: UUID,
        user_id: UUID,
    ) -> int:
        """Count transactions imported from an owned statement."""
        return fetch_count(
            conn,
            """
            SELECT COUNT(*) AS total
            FROM transactions
            WHERE statement_id = %s AND user_id = %s
            """,
            (statement_id, user_id),
        )
