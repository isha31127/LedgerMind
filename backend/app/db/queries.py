
from collections.abc import Sequence
from typing import Any

from psycopg import Connection
from psycopg.rows import dict_row

from app.db.exceptions import DatabaseQueryError


def fetch_one(
    conn: Connection,
    query: str,
    params: Sequence[Any] | None = None,
) -> dict[str, Any] | None:
    """Execute a SELECT query and return one row as a dictionary."""
    try:
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(query, params)
            return cursor.fetchone()

    except Exception as exc:
        raise DatabaseQueryError("Failed to fetch database record.") from exc


def fetch_all(
    conn: Connection,
    query: str,
    params: Sequence[Any] | None = None,
) -> list[dict[str, Any]]:
    """Execute a SELECT query and return all rows as dictionaries."""
    try:
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(query, params)
            return cursor.fetchall()

    except Exception as exc:
        raise DatabaseQueryError("Failed to fetch database records.") from exc


def execute(
    conn: Connection,
    query: str,
    params: Sequence[Any] | None = None,
) -> int:
    """Execute INSERT, UPDATE, or DELETE and return affected row count."""
    try:
        with conn.cursor() as cursor:
            cursor.execute(query, params)
            return cursor.rowcount

    except Exception as exc:
        raise DatabaseQueryError("Failed to execute database query.") from exc

def execute_returning(
    conn: Connection,
    query: str,
    params: Sequence[Any] | None = None,
) -> dict[str, Any] | None:
    """Execute a write query with RETURNING and return the resulting row."""
    try:
        with conn.cursor(row_factory=dict_row) as cursor:
            cursor.execute(query, params)
            return cursor.fetchone()

    except Exception as exc:
        raise DatabaseQueryError(
            "Failed to execute database query with RETURNING."
        ) from exc
