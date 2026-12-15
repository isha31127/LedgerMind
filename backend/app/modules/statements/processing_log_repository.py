from uuid import UUID

from psycopg import Connection

from app.core.db_helpers import fetch_one_dict

class StatementProcessingLogRepository:
    """Raw SQL repository for statement processing stage logs."""

    def create_stage_log(
        self,
        conn: Connection,
        statement_upload_id: UUID,
        stage: str,
    ) -> UUID:
        """Create a processing log when a stage begins."""

        query = """
            INSERT INTO statement_processing_logs (
                statement_upload_id,
                stage,
                status,
                total_records,
                successful_records,
                failed_records,
                started_at,
                created_at
            )
            VALUES (%s, %s, %s, 0, 0, 0, NOW(), NOW())
            RETURNING id
        """

        row = fetch_one_dict(
            conn,
            query,
            (statement_upload_id, stage, "processing"),
        )

        assert row is not None
        return row["id"]

    def complete_stage_log(
        self,
        conn: Connection,
        log_id: UUID,
        *,
        status: str,
        total_records: int,
        successful_records: int,
        failed_records: int,
        error_message: str | None = None,
    ) -> None:
        """Update a processing log when its stage finishes."""

        result = fetch_one_dict(
            conn,
            """
            UPDATE statement_processing_logs
            SET
                status = %s,
                total_records = %s,
                successful_records = %s,
                failed_records = %s,
                completed_at = NOW(),
                error_message = %s
            WHERE id = %s
            RETURNING id
            """,
            (
                status,
                total_records,
                successful_records,
                failed_records,
                error_message,
                log_id,
            ),
        )

        if result is None:
            raise ValueError("Processing log not found.")