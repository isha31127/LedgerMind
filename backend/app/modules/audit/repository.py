from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg import Connection, sql
from psycopg.types.json import Jsonb

from app.core.db_helpers import fetch_all_dicts, fetch_count, normalize_sql_value

AUDIT_LOG_COLUMNS = (
    "id, actor_user_id, actor_type, action, resource_type, "
    "resource_id, request_id, trace_id, outcome, metadata, created_at"
)
AUTH_EVENT_COLUMNS = (
    "id, user_id, event_type, status, HOST(ip_address) AS ip_address, "
    "user_agent, failure_reason, request_id, trace_id, created_at"
)


class AuditRepository:
    """Append-only raw Psycopg SQL repository for audit_logs and authentication_events."""

    def create_audit_log(
        self,
        conn: Connection,
        *,
        actor_user_id: UUID | None,
        actor_type: str,
        action: str,
        resource_type: str,
        resource_id: UUID | None,
        request_id: UUID | None,
        trace_id: str | None,
        outcome: str,
        metadata: dict[str, Any] | None,
        created_at: datetime,
    ) -> None:
        """Append a single audit_logs entry inside the active transaction."""
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO audit_logs (
                    actor_user_id,
                    actor_type,
                    action,
                    resource_type,
                    resource_id,
                    request_id,
                    trace_id,
                    outcome,
                    metadata,
                    created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    actor_user_id,
                    normalize_sql_value(actor_type),
                    action,
                    resource_type,
                    resource_id,
                    request_id,
                    trace_id,
                    normalize_sql_value(outcome),
                    Jsonb(metadata) if metadata is not None else None,
                    created_at,
                ),
            )

    def create_auth_event(
        self,
        conn: Connection,
        *,
        user_id: UUID | None,
        event_type: str,
        status: str,
        ip_address: str | None,
        user_agent: str | None,
        failure_reason: str | None,
        request_id: UUID | None,
        trace_id: str | None,
        created_at: datetime,
    ) -> None:
        """Append a single authentication_events entry inside the active transaction."""
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO authentication_events (
                    user_id,
                    event_type,
                    status,
                    ip_address,
                    user_agent,
                    failure_reason,
                    request_id,
                    trace_id,
                    created_at
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    normalize_sql_value(event_type),
                    normalize_sql_value(status),
                    ip_address,
                    user_agent,
                    failure_reason,
                    request_id,
                    trace_id,
                    created_at,
                ),
            )

    def list_audit_logs(
        self,
        conn: Connection,
        *,
        actor_user_id: UUID | None = None,
        action: str | None = None,
        resource_type: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Retrieve filtered paginated audit_logs rows."""
        conditions: list[sql.Composable] = [sql.SQL("TRUE")]
        params: list[Any] = []

        if actor_user_id is not None:
            conditions.append(sql.SQL("actor_user_id = %s"))
            params.append(actor_user_id)
        if action is not None:
            conditions.append(sql.SQL("action = %s"))
            params.append(action)
        if resource_type is not None:
            conditions.append(sql.SQL("resource_type = %s"))
            params.append(resource_type)

        where_clause = sql.SQL(" AND ").join(conditions)
        total = fetch_count(
            conn,
            sql.SQL("SELECT COUNT(*) AS total FROM audit_logs WHERE {where}").format(
                where=where_clause
            ),
            tuple(params),
        )
        rows = fetch_all_dicts(
            conn,
            sql.SQL(
                f"""
                SELECT {AUDIT_LOG_COLUMNS}
                FROM audit_logs
                WHERE {{where}}
                ORDER BY created_at DESC, id DESC
                LIMIT %s OFFSET %s
                """
            ).format(where=where_clause),
            tuple([*params, limit, offset]),
        )
        return rows, total

    def list_auth_events(
        self,
        conn: Connection,
        *,
        user_id: UUID | None = None,
        event_type: str | None = None,
        status: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        """Retrieve filtered paginated authentication_events rows."""
        conditions: list[sql.Composable] = [sql.SQL("TRUE")]
        params: list[Any] = []

        if user_id is not None:
            conditions.append(sql.SQL("user_id = %s"))
            params.append(user_id)
        if event_type is not None:
            conditions.append(sql.SQL("event_type = %s"))
            params.append(event_type)
        if status is not None:
            conditions.append(sql.SQL("status = %s"))
            params.append(status)

        where_clause = sql.SQL(" AND ").join(conditions)
        total = fetch_count(
            conn,
            sql.SQL(
                "SELECT COUNT(*) AS total FROM authentication_events WHERE {where}"
            ).format(where=where_clause),
            tuple(params),
        )
        rows = fetch_all_dicts(
            conn,
            sql.SQL(
                f"""
                SELECT {AUTH_EVENT_COLUMNS}
                FROM authentication_events
                WHERE {{where}}
                ORDER BY created_at DESC, id DESC
                LIMIT %s OFFSET %s
                """
            ).format(where=where_clause),
            tuple([*params, limit, offset]),
        )
        return rows, total
