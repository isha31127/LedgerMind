from langchain_core.callbacks import BaseCallbackHandler
import logging
from typing import Any, Literal
from uuid import UUID
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

logger = logging.getLogger(__name__)

ExecutionType = Literal["AGENT", "TOOL"]
ExecutionStatus = Literal["SUCCESS", "FAILED"]


def start_execution(
    pool: ConnectionPool,
    user_id: UUID | None,
    agent_name: str,
    execution_type: ExecutionType,
    trace_id: str,
    parent_execution_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:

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
        VALUES (%s, %s, %s, %s, 'RUNNING', %s, NOW(), %s)
        RETURNING *
    """

    with pool.connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (
                    user_id,
                    agent_name,
                    execution_type,
                    parent_execution_id,
                    trace_id,
                    Jsonb(metadata) if metadata is not None else None,
                ),
            )
            result = cur.fetchone()

    return dict(result)


def finish_execution(
    pool: ConnectionPool,
    execution_id: UUID,
    status: ExecutionStatus,
    error_code: str | None = None,
    error_message: str | None = None,
) -> dict[str, Any] | None:

    query = """
        UPDATE agent_execution_logs
        SET
            status = %s,
            completed_at = NOW(),
            duration_ms = (
                EXTRACT(EPOCH FROM (NOW() - started_at)) * 1000
            )::BIGINT,
            error_code = %s,
            error_message = %s
        WHERE id = %s
          AND status = 'RUNNING'
        RETURNING *
    """

    with pool.connection() as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            cur.execute(
                query,
                (
                    status,
                    error_code,
                    error_message,
                    execution_id,
                ),
            )
            result = cur.fetchone()

    return dict(result) if result else None

class ExecutionTrackingCallbackHandler(BaseCallbackHandler):

    def __init__(
        self,
        pool: ConnectionPool,
        user_id: UUID,
        trace_id: str,
        parent_execution_id: UUID,
    ):
        super().__init__()

        self.pool = pool
        self.user_id = user_id
        self.trace_id = trace_id
        self.parent_execution_id = parent_execution_id

        self.tool_executions: dict[UUID, UUID] = {}

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:

        tool_name = serialized.get("name", "unknown_tool")

        try:
            execution = start_execution(
                pool=self.pool,
                user_id=self.user_id,
                agent_name=tool_name,
                execution_type="TOOL",
                trace_id=self.trace_id,
                parent_execution_id=self.parent_execution_id,
                metadata={"input_length": len(input_str)},
            )

            self.tool_executions[run_id] = execution["id"]

        except Exception:
            logger.exception("Could not start tool execution tracking.")

    def on_tool_end(
        self,
        output: Any,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:

        execution_id = self.tool_executions.pop(run_id, None)

        if execution_id is None:
            return

        try:
            finish_execution(
                pool=self.pool,
                execution_id=execution_id,
                status="SUCCESS",
            )
        except Exception:
            logger.exception("Could not finish tool execution tracking.")

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:

        execution_id = self.tool_executions.pop(run_id, None)

        if execution_id is None:
            return

        try:
            finish_execution(
                pool=self.pool,
                execution_id=execution_id,
                status="FAILED",
                error_code=type(error).__name__,
                error_message="Tool execution failed.",
            )
        except Exception:
            logger.exception("Could not record tool execution failure.")
