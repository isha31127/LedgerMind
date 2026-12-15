from typing import Any
from uuid import UUID

from psycopg import Connection, sql

from app.core.db_helpers import fetch_all_dicts, fetch_count, fetch_one_dict
from app.modules.statements.schema import (
    StatementUploadCreate,
    StatementUploadFilterParams,
)
from app.schemas.enums import StatementUploadStatus

STATEMENT_UPLOAD_COLUMNS = (
    "id, user_id, account_id, file_name, file_type, "
    "file_path, upload_status, total_transactions, uploaded_at"
)
STATEMENT_UPLOAD_METADATA_COLUMNS = (
    "id, user_id, account_id, file_name, file_type, "
    "upload_status, total_transactions, uploaded_at"
)


class StatementRepository:
    """Raw Psycopg SQL repository for the statement_uploads table."""

    def create(
        self,
        conn: Connection,
        data: StatementUploadCreate,
    ) -> dict[str, Any]:
        """Insert a statement upload metadata record and return the persisted row."""
        query = f"""
            INSERT INTO statement_uploads (
                id,
                user_id,
                account_id,
                file_name,
                file_type,
                file_path,
                upload_status,
                total_transactions
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING {STATEMENT_UPLOAD_COLUMNS}
        """
        row = fetch_one_dict(
            conn,
            query,
            (
                data.id,
                data.user_id,
                data.account_id,
                data.file_name,
                data.file_type,
                data.file_path,
                data.upload_status,
                data.total_transactions,
            ),
        )
        assert row is not None
        return row

    def get_by_id_and_user(
        self,
        conn: Connection,
        statement_upload_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch safe statement upload metadata scoped to user_id."""
        return fetch_one_dict(
            conn,
            f"""
            SELECT {STATEMENT_UPLOAD_METADATA_COLUMNS}
            FROM statement_uploads
            WHERE id = %s AND user_id = %s
            """,
            (statement_upload_id, user_id),
        )

    def list_by_user(
        self,
        conn: Connection,
        user_id: UUID,
        *,
        filters: StatementUploadFilterParams,
        limit: int,
        offset: int,
    ) -> tuple[list[dict[str, Any]], int]:
        """Fetch a paginated and filtered list of statement upload metadata for user_id."""
        conditions: list[sql.Composable] = [sql.SQL("user_id = %s")]
        params: list[Any] = [user_id]

        if filters.account_id is not None:
            conditions.append(sql.SQL("account_id = %s"))
            params.append(filters.account_id)
        if filters.upload_status is not None:
            conditions.append(sql.SQL("upload_status = %s"))
            params.append(filters.upload_status)

        where_clause = sql.SQL(" AND ").join(conditions)

        count_query = sql.SQL(
            "SELECT COUNT(*) AS total FROM statement_uploads WHERE {where}"
        ).format(where=where_clause)
        total = fetch_count(conn, count_query, tuple(params))

        list_query = sql.SQL(
            f"""
            SELECT {STATEMENT_UPLOAD_METADATA_COLUMNS}
            FROM statement_uploads
            WHERE {{where}}
            ORDER BY uploaded_at DESC, id DESC
            LIMIT %s OFFSET %s
            """
        ).format(where=where_clause)
        rows = fetch_all_dicts(conn, list_query, tuple([*params, limit, offset]))
        return rows, total

    def update_status(
        self,
        conn: Connection,
        statement_upload_id: UUID,
        user_id: UUID,
        upload_status: StatementUploadStatus,
        *,
        total_transactions: int | None = None,
    ) -> dict[str, Any] | None:
        """Update upload_status (and optional total_transactions) for a user's upload."""
        if total_transactions is not None:
            query = f"""
                UPDATE statement_uploads
                SET upload_status = %s, total_transactions = %s
                WHERE id = %s AND user_id = %s
                RETURNING {STATEMENT_UPLOAD_METADATA_COLUMNS}
            """
            params: tuple[Any, ...] = (
                upload_status,
                total_transactions,
                statement_upload_id,
                user_id,
            )
        else:
            query = f"""
                UPDATE statement_uploads
                SET upload_status = %s
                WHERE id = %s AND user_id = %s
                RETURNING {STATEMENT_UPLOAD_METADATA_COLUMNS}
            """
            params = (upload_status, statement_upload_id, user_id)

        return fetch_one_dict(conn, query, params)
    
    
    def get_processing_record_by_id_and_user(
        self,
        conn: Connection,
        statement_upload_id: UUID,
        user_id: UUID,
    ) -> dict[str, Any] | None:
        """Fetch an owned statement record, including its internal file path."""
        query = f"""
            SELECT {STATEMENT_UPLOAD_COLUMNS}
            FROM statement_uploads
            WHERE id = %s AND user_id = %s
        """
        return fetch_one_dict(
            conn,
            query,
            (statement_upload_id, user_id),
        )

