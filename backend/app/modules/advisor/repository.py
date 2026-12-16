from typing import Any, Literal
from uuid import UUID

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


ALLOWED_ROLES = {"user", "assistant", "tool"}
ALLOWED_SESSION_STATUSES = {"active", "archived", "closed"}


def create_session(
    conn: Connection,
    user_id: UUID,
    session_title: str | None = None,
) -> dict:
    """Create a new advisor conversation session."""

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
            status,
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
    """Retrieve a session only if it belongs to the user."""

    query = """
        SELECT
            id,
            user_id,
            session_title,
            status,
            created_at,
            updated_at
        FROM advisor_sessions
        WHERE id = %s
          AND user_id = %s;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (session_id, user_id))
        return cursor.fetchone()


def update_session_status(
    conn: Connection,
    session_id: UUID,
    user_id: UUID,
    status: str,
) -> dict | None:
    """
    Update session status only when the session belongs to the user.

    Returns None when the session does not exist or
    does not belong to the supplied user.
    """

    if status not in ALLOWED_SESSION_STATUSES:
        raise ValueError("Invalid advisor session status.")

    query = """
        UPDATE advisor_sessions
        SET
            status = %s,
            updated_at = NOW()
        WHERE id = %s
          AND user_id = %s
        RETURNING
            id,
            user_id,
            session_title,
            status,
            created_at,
            updated_at;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (status, session_id, user_id))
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
    execution_id: UUID | None = None,
) -> dict | None:
    """
    Save a message only when the session belongs to the user.

    Optionally associates the message with an agent execution.
    Returns None when the session does not belong to the user.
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
            metadata,
            execution_id
        )
        SELECT
            id,
            %s,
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
            execution_id,
            created_at;
    """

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
                execution_id,
            ),
        )

        return cursor.fetchone()


def get_conversation_history(
    conn: Connection,
    session_id: UUID,
    user_id: UUID,
    limit: int = 20,
) -> list[dict]:
    """Retrieve the latest messages in chronological order."""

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
            recent.execution_id,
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
                m.execution_id,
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


def get_user_sessions(
    conn: Connection,
    user_id: UUID,
) -> list[dict]:
    """Retrieve all advisor sessions belonging to a user."""

    query = """
        SELECT
            id,
            user_id,
            session_title,
            status,
            created_at,
            updated_at
        FROM advisor_sessions
        WHERE user_id = %s
        ORDER BY updated_at DESC;
    """

    with conn.cursor(row_factory=dict_row) as cursor:
        cursor.execute(query, (user_id,))
        return cursor.fetchall()
