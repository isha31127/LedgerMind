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
        """Check case-insensitive category name uniqueness for a user."""
        if exclude_id is None:
            row = fetch_one_dict(
                conn,
                """
                SELECT id
                FROM transaction_categories
                WHERE user_id = %s AND LOWER(name) = LOWER(%s)
                """,
                (user_id, name),
            )
        else:
            row = fetch_one_dict(
                conn,
                """
                SELECT id
                FROM transaction_categories
                WHERE user_id = %s AND LOWER(name) = LOWER(%s) AND id <> %s
                """,
                (user_id, name, exclude_id),
            )
        return row is not None

    def list_accessible(
        self,
        conn: Connection,
        user_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """List shared system categories and custom categories owned by user_id."""
        total = fetch_count(
            conn,
            """
            SELECT COUNT(*) AS total
            FROM transaction_categories
            WHERE (is_system = TRUE AND user_id IS NULL) OR user_id = %s
            """,
            (user_id,),
        )
        rows = fetch_all_dicts(
            conn,
            f"""
            SELECT {CATEGORY_COLUMNS}
            FROM transaction_categories
            WHERE (is_system = TRUE AND user_id IS NULL) OR user_id = %s
            ORDER BY is_system DESC, name ASC
            LIMIT %s OFFSET %s
            """,
            (user_id, limit, offset),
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
