from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection, sql

from app.core.db_helpers import (
    build_update_parts,
    execute_delete,
    fetch_all_dicts,
    fetch_count,
    fetch_one_dict,
)
from app.modules.categories.schema import CategoryCreate
from app.schemas.enums import CategoryTransactionType

CATEGORY_COLUMNS = "id, user_id, name, transaction_type, is_system, created_at"
UPDATABLE_CATEGORY_COLUMNS = frozenset({"name", "transaction_type"})


class CategoryRepository:
    """Raw Psycopg SQL repository for the transaction_categories table."""

    def create(self, conn: Connection, data: CategoryCreate) -> dict[str, Any]:
        """Insert a new category row and return the created record."""
        row = fetch_one_dict(
            conn,
            f"""
            INSERT INTO transaction_categories (
                id, user_id, name, transaction_type, is_system
            )
            VALUES (%s, %s, %s, %s, %s)
            RETURNING {CATEGORY_COLUMNS}
            """,
            (
                uuid4(),
                data.user_id,
                data.name,
                data.transaction_type,
                data.is_system,
            ),
        )
        assert row is not None
        return row

    def exists_user_category_name(
        self,
        conn: Connection,
        user_id: UUID,
        name: str,
        *,
        exclude_id: UUID | None = None,
    ) -> bool:
        """Check whether the name is taken by the user's or a system category."""
        query = """
            SELECT id
            FROM transaction_categories
            WHERE (user_id = %s OR (is_system = TRUE AND user_id IS NULL))
              AND LOWER(name) = LOWER(%s)
        """
        params: tuple[Any, ...] = (user_id, name)
        if exclude_id is not None:
            query += " AND id <> %s"
            params += (exclude_id,)
        query += " LIMIT 1"
        return fetch_one_dict(conn, query, params) is not None

    def list_accessible(
        self,
        conn: Connection,
        user_id: UUID,
        *,
        limit: int,
        offset: int,
        transaction_type: CategoryTransactionType | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        """List shared system categories and custom categories owned by user_id."""
        where_clause = "((is_system = TRUE AND user_id IS NULL) OR user_id = %s)"
        filter_params: tuple[Any, ...] = (user_id,)
        if transaction_type is not None:
            where_clause += " AND transaction_type = %s"
            filter_params += (transaction_type,)

        total = fetch_count(
            conn,
            f"""
            SELECT COUNT(*) AS total
            FROM transaction_categories
            WHERE {where_clause}
            """,
            filter_params,
        )
        rows = fetch_all_dicts(
            conn,
            f"""
            SELECT {CATEGORY_COLUMNS}
            FROM transaction_categories
            WHERE {where_clause}
            ORDER BY is_system DESC, name ASC
            LIMIT %s OFFSET %s
            """,
            (*filter_params, limit, offset),
        )
        return rows, total

    def get_by_id(
        self,
        conn: Connection,
        category_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch a category row by primary key for ownership/system checks."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {CATEGORY_COLUMNS}
            FROM transaction_categories
            WHERE id = %s
            """,
            (category_id,),
        )

    def get_accessible_by_id(
        self,
        conn: Connection,
        category_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch a category if it is a shared system category or owned by user_id."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {CATEGORY_COLUMNS}
            FROM transaction_categories
            WHERE id = %s
              AND ((is_system = TRUE AND user_id IS NULL) OR user_id = %s)
            """,
            (category_id, user_id),
        )

    def is_referenced(self, conn: Connection, category_id: UUID) -> bool:
        """Check whether any transaction, recurring entry or budget uses it."""
        row = fetch_one_dict(
            conn,
            """
            SELECT (
                EXISTS (SELECT 1 FROM transactions WHERE category_id = %s)
                OR EXISTS (
                    SELECT 1 FROM recurring_transactions WHERE category_id = %s
                )
                OR EXISTS (SELECT 1 FROM budgets WHERE category_id = %s)
            ) AS referenced
            """,
            (category_id, category_id, category_id),
        )
        return bool(row and row["referenced"])

    def has_budget_conflict(
        self,
        conn: Connection,
        user_id: UUID,
        source_id: UUID,
        target_id: UUID,
    ) -> bool:
        """Check whether moving budgets would create identical budgets."""
        row = fetch_one_dict(
            conn,
            """
            SELECT s.id
            FROM budgets AS s
            JOIN budgets AS t
              ON t.user_id = s.user_id
             AND t.period IS NOT DISTINCT FROM s.period
             AND t.start_date = s.start_date
             AND t.end_date IS NOT DISTINCT FROM s.end_date
            WHERE s.user_id = %s AND s.category_id = %s AND t.category_id = %s
            LIMIT 1
            """,
            (user_id, source_id, target_id),
        )
        return row is not None

    def reassign_references(
        self,
        conn: Connection,
        user_id: UUID,
        source_id: UUID,
        target_id: UUID,
    ) -> None:
        """Move the user's records from one category to another (no commit)."""
        params = (target_id, user_id, source_id)
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE transactions SET category_id = %s "
                "WHERE user_id = %s AND category_id = %s",
                params,
            )
            cur.execute(
                "UPDATE recurring_transactions SET category_id = %s "
                "WHERE user_id = %s AND category_id = %s",
                params,
            )
            cur.execute(
                "UPDATE budgets SET category_id = %s "
                "WHERE user_id = %s AND category_id = %s",
                params,
            )

    def update(
        self,
        conn: Connection,
        category_id: UUID,
        user_id: UUID,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Partially update a user-owned non-system category."""
        assignments, values = build_update_parts(
            updates, UPDATABLE_CATEGORY_COLUMNS
        )
        query = sql.SQL(
            "UPDATE transaction_categories SET {fields} "
            "WHERE id = %s AND user_id = %s AND is_system = FALSE "
            "RETURNING " + CATEGORY_COLUMNS
        ).format(fields=sql.SQL(", ").join(assignments))
        return fetch_one_dict(conn, query, (*values, category_id, user_id))

    def delete(
        self,
        conn: Connection,
        category_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete a user-owned non-system category."""
        return execute_delete(
            conn,
            """
            DELETE FROM transaction_categories
            WHERE id = %s AND user_id = %s AND is_system = FALSE
            """,
            (category_id, user_id),
        )