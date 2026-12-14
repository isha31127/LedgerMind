from typing import Any, Literal
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


ALLOWED_ROLES = {"user", "assistant", "tool"}
ExecutionType = Literal["AGENT", "TOOL"]
ExecutionStatus = Literal["RUNNING", "SUCCESS", "FAILED"]

ALLOWED_EXECUTION_TYPES = {"AGENT", "TOOL"}
ALLOWED_FINAL_STATUSES = {"SUCCESS", "FAILED"}


def validate_execution_type(execution_type: str) -> None:
    if execution_type not in ALLOWED_EXECUTION_TYPES:
        raise ValueError("Invalid execution type.")


def validate_final_status(status: str) -> None:
    if status not in ALLOWED_FINAL_STATUSES:
        raise ValueError("Invalid final execution status.")

def create_execution(
    conn,
    user_id: UUID,
    agent_name: str,
    execution_type: ExecutionType,
    trace_id: str,
    parent_execution_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:

    validate_execution_type(execution_type)

    if not agent_name or len(agent_name) > 100:
        raise ValueError("Invalid agent name.")

    if not trace_id or len(trace_id) > 64:
        raise ValueError("Invalid trace ID.")

    if metadata is not None and not isinstance(metadata, dict):
        raise ValueError("Execution metadata must be a dictionary.")

    with conn.cursor(row_factory=dict_row) as cursor:

        # Verify parent execution ownership before creating a child.
        if parent_execution_id is not None:
            cursor.execute(
                """
                SELECT id
                FROM agent_execution_logs
                WHERE id = %s
                  AND user_id = %s
                """,
                (parent_execution_id, user_id),
            )

            parent = cursor.fetchone()

            if parent is None:
                raise ValueError("Parent execution not found.")

        cursor.execute(
            """
            INSERT INTO agent_execution_logs (
                user_id,
                agent_name,
                execution_type,
                parent_execution_id,
                status,
                trace_id,
                started_at,
                metadata
            )
            VALUES (
                %s, %s, %s, %s, 'RUNNING', %s, NOW(), %s
            )
            RETURNING *
            """,
            (
                user_id,
                agent_name,
                execution_type,
                parent_execution_id,
                trace_id,
                Jsonb(metadata) if metadata is not None else None,
            ),
        )

        execution = cursor.fetchone()

        return execution
def get_execution(
    conn,
    execution_id: UUID,
    user_id: UUID,
) -> dict[str, Any] | None:

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT *
            FROM agent_execution_logs
            WHERE id = %s
              AND user_id = %s
            """,
            (execution_id, user_id),
        )

        return cursor.fetchone()
def get_user_executions(
    conn,
    user_id: UUID,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:

    if not 1 <= limit <= 100:
        raise ValueError("Limit must be between 1 and 100.")

    if offset < 0:
        raise ValueError("Offset cannot be negative.")

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT *
            FROM agent_execution_logs
            WHERE user_id = %s
            ORDER BY started_at DESC
            LIMIT %s OFFSET %s
            """,
            (user_id, limit, offset),
        )

        return cursor.fetchall()

def get_trace_executions(
    conn,
    trace_id: str,
    user_id: UUID,
) -> list[dict[str, Any]]:

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            SELECT *
            FROM agent_execution_logs
            WHERE trace_id = %s
              AND user_id = %s
            ORDER BY started_at ASC
            """,
            (trace_id, user_id),
        )

        return cursor.fetchall()

def update_execution_status(
    conn,
    execution_id: UUID,
    status: Literal["SUCCESS", "FAILED"],
    error_code: str | None = None,
    error_message: str | None = None,
) -> dict[str, Any] | None:

    validate_final_status(status)

    if error_code is not None and len(error_code) > 100:
        raise ValueError("Error code is too long.")

    if error_message is not None and len(error_message) > 2000:
        raise ValueError("Error message is too long.")

    # Do not attach error information to successful executions.
    if status == "SUCCESS":
        error_code = None
        error_message = None

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            """
            UPDATE agent_execution_logs
            SET
                status = %s,
                completed_at = NOW(),
                duration_ms = GREATEST(
                    0,
                    FLOOR(
                        EXTRACT(EPOCH FROM (NOW() - started_at)) * 1000
                    )
                )::BIGINT,
                error_code = %s,
                error_message = %s
            WHERE id = %s
              AND status = 'RUNNING'
            RETURNING *
            """,
            (
                status,
                error_code,
                error_message,
                execution_id,
            ),
        )

        return cursor.fetchone()



def create_session(
    conn: Connection,
    user_id: UUID,
    session_title: str | None = None,
) -> dict:
    """
    Create a new advisor conversation session.
    """

    query = """
        INSERT INTO advisor_sessions (
            user_id,
            session_title
        )
        VALUES (%s, %s)
        RETURNING
            id,
            user_id,
            session_title,
            created_at,
            updated_at;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (user_id, session_title))
        return cursor.fetchone()


def get_session(
    conn: Connection,
    session_id: UUID,
    user_id: UUID,
) -> dict | None:
    """
    Retrieve a session only if it belongs to the user.
    """

    query = """
        SELECT
            id,
            user_id,
            session_title,
            created_at,
            updated_at
        FROM advisor_sessions
        WHERE id = %s
          AND user_id = %s;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (session_id, user_id))
        return cursor.fetchone()


def create_message(
    conn: Connection,
    session_id: UUID,
    user_id: UUID,
    role: str,
    content: str,
    agent_name: str | None = None,
    tool_name: str | None = None,
    metadata: dict | None = None,
) -> dict | None:
    """
    Save a message only when the session belongs to the user.

    Returns None when the session does not exist or
    does not belong to the supplied user.
    """

    if role not in ALLOWED_ROLES:
        raise ValueError("Invalid advisor message role.")

    query = """
        WITH owned_session AS (
            UPDATE advisor_sessions
            SET updated_at = NOW()
            WHERE id = %s
              AND user_id = %s
            RETURNING id
        )
        INSERT INTO advisor_messages (
            session_id,
            role,
            content,
            agent_name,
            tool_name,
            metadata
        )
        SELECT
            id,
            %s,
            %s,
            %s,
            %s,
            %s
        FROM owned_session
        RETURNING
            id,
            session_id,
            role,
            content,
            agent_name,
            tool_name,
            metadata,
            created_at;
    """

    from psycopg.types.json import Jsonb

    json_metadata = Jsonb(metadata) if metadata is not None else None

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(
            query,
            (
                session_id,
                user_id,
                role,
                content,
                agent_name,
                tool_name,
                json_metadata,
            ),
        )

        return cursor.fetchone()


def get_conversation_history(
    conn: Connection,
    session_id: UUID,
    user_id: UUID,
    limit: int = 20,
) -> list[dict]:
    """
    Retrieve the latest messages in chronological order.
    """

    if limit < 1:
        raise ValueError("History limit must be greater than zero.")

    query = """
        SELECT
            recent.id,
            recent.session_id,
            recent.role,
            recent.content,
            recent.agent_name,
            recent.tool_name,
            recent.metadata,
            recent.created_at
        FROM (
            SELECT
                m.id,
                m.session_id,
                m.role,
                m.content,
                m.agent_name,
                m.tool_name,
                m.metadata,
                m.created_at
            FROM advisor_messages AS m
            INNER JOIN advisor_sessions AS s
                ON s.id = m.session_id
            WHERE s.id = %s
              AND s.user_id = %s
            ORDER BY m.created_at DESC, m.id DESC
            LIMIT %s
        ) AS recent
        ORDER BY recent.created_at ASC, recent.id ASC;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (session_id, user_id, limit))
        return cursor.fetchall()
def get_user_sessions(conn: Connection, user_id: UUID) -> list[dict]:
    query = """
        SELECT id, user_id, session_title, created_at, updated_at
        FROM advisor_sessions
        WHERE user_id = %s
        ORDER BY updated_at DESC;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (user_id,))
        return cursor.fetchall()

def count_user_executions(conn, user_id: UUID) -> int:
    """
    Return the total number of executions belonging to a user.
    """
    with conn.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(*)
            FROM agent_execution_logs
            WHERE user_id = %s
            """,
            (user_id,),
        )

        result = cursor.fetchone()
        return result[0]