
from uuid import UUID
from psycopg.types.json import Jsonb


class OrchestrationRepository:

    def __init__(self, db_pool):
        self.db_pool = db_pool

    def create_execution(
        self,
        user_id: UUID,
        agent_name: str,
        execution_type: str,
        parent_execution_id: UUID | None = None,
        trace_id: str | None = None,
        metadata: dict | None = None,
    ):

        query = """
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
                %s, %s, %s, %s, 'RUNNING',
                %s, NOW(), %s
            )
            RETURNING id
        """

        with self.db_pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    query,
                    (
                        user_id,
                        agent_name,
                        execution_type,
                        parent_execution_id,
                        trace_id,
                        Jsonb(metadata or {}),
                    ),
                )
                execution = cur.fetchone()

        return execution[0]

    def complete_execution(
        self,
        execution_id: UUID,
        status: str,
        metadata: dict | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ):

        query = """
            UPDATE agent_execution_logs
            SET
                status = %s,
                completed_at = NOW(),
                duration_ms = (
                    EXTRACT(
                        EPOCH FROM (NOW() - started_at)
                    ) * 1000
                )::BIGINT,
                metadata = COALESCE(metadata, '{}'::jsonb)
                           || %s::jsonb,
                error_code = %s,
                error_message = %s
            WHERE id = %s
              AND status = 'RUNNING'
        """

        with self.db_pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    query,
                    (
                        status,
                        Jsonb(metadata or {}),
                        error_code,
                        error_message,
                        execution_id,
                    ),
                )

                return cur.rowcount == 1
