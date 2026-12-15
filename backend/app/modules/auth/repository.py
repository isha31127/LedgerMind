from typing import Any
from uuid import UUID, uuid4

from psycopg import Connection
from psycopg.rows import dict_row


class AuthRepository:
    """Raw Psycopg SQL repository for user authentication records."""

    def get_user_by_id(
        self,
        conn: Connection,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch safe public user columns by primary key UUID."""
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, full_name, email, created_at
                FROM users
                WHERE id = %s
                """,
                (user_id,),
            )
            row = cur.fetchone()
        return dict(row) if row is not None else None

    def get_user_by_email(
        self,
        conn: Connection,
        email: str,
    ) -> dict[str, Any] | None:
        """Fetch a user record by case-insensitive email address."""
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT id, full_name, email, password_hash, created_at
                FROM users
                WHERE LOWER(email) = LOWER(%s)
                """,
                (email,),
            )
            row = cur.fetchone()
        return dict(row) if row is not None else None

    def create_user(
        self,
        conn: Connection,
        *,
        full_name: str,
        email: str,
        password_hash: str,
    ) -> dict[str, Any]:
        """Persist a new user row and return safe public user columns."""
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                INSERT INTO users (id, full_name, email, password_hash)
                VALUES (%s, %s, %s, %s)
                RETURNING id, full_name, email, created_at
                """,
                (uuid4(), full_name, email, password_hash),
            )
            row = cur.fetchone()
        assert row is not None
        return dict(row)

    def assign_role(
        self,
        conn: Connection,
        user_id: UUID,
        role_name: str = "USER",
    ) -> None:
        """Assign an RBAC role to a newly registered user idempotently (no commit)."""
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO user_roles (user_id, role_id)
                SELECT %s, r.id
                FROM roles AS r
                WHERE UPPER(r.name) = UPPER(%s)
                ON CONFLICT (user_id, role_id) DO NOTHING
                """,
                (user_id, role_name),
            )
