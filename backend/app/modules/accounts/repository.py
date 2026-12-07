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
from app.modules.accounts.schema import AccountCreate

ACCOUNT_COLUMNS = (
    "id, user_id, name, account_type, balance, currency, created_at"
)
UPDATABLE_ACCOUNT_COLUMNS = frozenset(
    {"name", "account_type", "balance", "currency"}
)


class AccountRepository:
    """Raw Psycopg SQL repository for the accounts table."""

    def create(self, conn: Connection, data: AccountCreate) -> dict[str, Any]:
        """Insert a new account row and return the created record."""
        query = f"""
            INSERT INTO accounts (id, user_id, name, account_type, balance, currency)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING {ACCOUNT_COLUMNS}
        """
        row = fetch_one_dict(
            conn,
            query,
            (
                uuid4(),
                data.user_id,
                data.name,
                data.account_type,
                data.balance,
                data.currency,
            ),
        )
        assert row is not None
        return row

    def list_by_user(
        self,
        conn: Connection,
        user_id: UUID,
        *,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Fetch a paginated page of accounts belonging to user_id and total count."""
        total = fetch_count(
            conn,
            "SELECT COUNT(*) AS total FROM accounts WHERE user_id = %s",
            (user_id,),
        )
        rows = fetch_all_dicts(
            conn,
            f"""
            SELECT {ACCOUNT_COLUMNS}
            FROM accounts
            WHERE user_id = %s
            ORDER BY created_at DESC
            LIMIT %s OFFSET %s
            """,
            (user_id, limit, offset),
        )
        return rows, total

    def get_by_id_and_user(
        self,
        conn: Connection,
        account_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch a single account scoped to user_id."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {ACCOUNT_COLUMNS}
            FROM accounts
            WHERE id = %s AND user_id = %s
            """,
            (account_id, user_id),
        )

    def update(
        self,
        conn: Connection,
        account_id: UUID,
        user_id: UUID,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Partially update an account owned by user_id and return updated row."""
        assignments, values = build_update_parts(
            updates, UPDATABLE_ACCOUNT_COLUMNS
        )
        query = sql.SQL(
            "UPDATE accounts SET {fields} WHERE id = %s AND user_id = %s "
            "RETURNING " + ACCOUNT_COLUMNS
        ).format(fields=sql.SQL(", ").join(assignments))
        return fetch_one_dict(conn, query, (*values, account_id, user_id))

    def delete(
        self,
        conn: Connection,
        account_id: UUID,
        user_id: UUID,
    ) -> bool:
        """Delete an account owned by user_id."""
        return execute_delete(
            conn,
            "DELETE FROM accounts WHERE id = %s AND user_id = %s",
            (account_id, user_id),
        )
