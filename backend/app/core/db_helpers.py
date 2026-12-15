from collections.abc import Sequence
from enum import StrEnum
import logging
import time
from typing import Any

import psycopg
from psycopg import Connection, errors, sql
from psycopg.rows import dict_row

from app.core.exceptions import ConflictError, DatabaseOperationError
from app.observability.metrics import record_database_error, record_db_query
from app.observability.tracing import start_span

logger = logging.getLogger(__name__)


def normalize_sql_value(value: Any) -> Any:
    """Convert StrEnum values to plain strings for Psycopg parameter binding."""
    if isinstance(value, StrEnum):
        return value.value
    return value


def fetch_one_dict(
    conn: Connection,
    query: sql.Composable | str,
    params: Sequence[Any] = (),
) -> dict[str, Any] | None:
    """Execute a query and return a single row as a dict, or None."""
    bound_params = tuple(normalize_sql_value(item) for item in params)
    started = time.perf_counter()
    try:
        with start_span("db.fetch_one", component="database", only_if_active=True):
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(query, bound_params)
                row = cur.fetchone()
    finally:
        record_db_query("fetch_one", time.perf_counter() - started)
    return dict(row) if row is not None else None


def fetch_all_dicts(
    conn: Connection,
    query: sql.Composable | str,
    params: Sequence[Any] = (),
) -> list[dict[str, Any]]:
    """Execute a query and return all rows as a list of dicts."""
    bound_params = tuple(normalize_sql_value(item) for item in params)
    started = time.perf_counter()
    try:
        with start_span("db.fetch_all", component="database", only_if_active=True):
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(query, bound_params)
                rows = cur.fetchall()
    finally:
        record_db_query("fetch_all", time.perf_counter() - started)
    return [dict(row) for row in rows]


def fetch_count(
    conn: Connection,
    query: sql.Composable | str,
    params: Sequence[Any] = (),
) -> int:
    """Execute a COUNT(*) query and return the integer count."""
    row = fetch_one_dict(conn, query, params)
    if row is None:
        return 0
    return int(row["total"])


def execute_delete(
    conn: Connection,
    query: sql.Composable | str,
    params: Sequence[Any] = (),
) -> bool:
    """Execute a DELETE statement and return True if at least one row was deleted."""
    bound_params = tuple(normalize_sql_value(item) for item in params)
    started = time.perf_counter()
    try:
        with start_span("db.delete", component="database", only_if_active=True):
            with conn.cursor() as cur:
                cur.execute(query, bound_params)
                return cur.rowcount > 0
    finally:
        record_db_query("delete", time.perf_counter() - started)


def build_update_parts(
    updates: dict[str, Any],
    allowed_columns: frozenset[str],
) -> tuple[list[sql.Composable], list[Any]]:
    """Build parameterized SQL SET assignments for allowlisted columns only."""
    assignments: list[sql.Composable] = []
    values: list[Any] = []
    for column, value in updates.items():
        if column not in allowed_columns:
            raise ValueError(f"Column {column!r} is not updatable.")
        assignments.append(sql.SQL("{} = %s").format(sql.Identifier(column)))
        values.append(normalize_sql_value(value))
    return assignments, values


def map_psycopg_error(
    exc: psycopg.Error,
    *,
    conflict_detail: str = "Operation conflicts with existing records.",
) -> ConflictError | DatabaseOperationError:
    """Translate Psycopg exceptions into safe application errors without leaking SQL."""
    logger.warning("Database operation error (%s).", type(exc).__name__)
    if isinstance(exc, (errors.ForeignKeyViolation, errors.UniqueViolation)):
        return ConflictError(conflict_detail)
    record_database_error("query")
    return DatabaseOperationError()
