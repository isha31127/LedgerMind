from typing import Any

from psycopg import Connection

from app.core.db_helpers import fetch_one_dict
from app.modules.statements.schema import StatementUploadCreate

STATEMENT_UPLOAD_COLUMNS = (
    "id, user_id, account_id, file_name, file_type, "
    "file_path, upload_status, total_transactions, uploaded_at"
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
