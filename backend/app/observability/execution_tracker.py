from langchain_core.callbacks import BaseCallbackHandler
import logging
import time
from typing import Any, Literal
from uuid import UUID
from psycopg_pool import ConnectionPool
from app.modules.advisor import repository
from app.observability.metrics import record_tool_execution

logger = logging.getLogger(__name__)

ExecutionType = Literal["AGENT", "TOOL"]

ExecutionStatus = Literal["SUCCESS", "FAILED"]


def start_execution(
    pool: ConnectionPool,
    user_id: UUID,
    agent_name: str,
    execution_type: ExecutionType,
    trace_id: str,
    parent_execution_id: UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Create a new execution record.

    New executions always start with RUNNING status.
    """

    with pool.connection() as conn:
        execution = repository.create_execution(
            conn=conn,
            user_id=user_id,
            agent_name=agent_name,
            execution_type=execution_type,
            trace_id=trace_id,
            parent_execution_id=parent_execution_id,
            metadata=metadata,
        )

    return execution


def finish_execution(
    pool: ConnectionPool,
    execution_id: UUID,
    status: ExecutionStatus,
    error_code: str | None = None,
    error_message: str | None = None,
) -> dict[str, Any] | None:
    """
    Finish an execution with SUCCESS or FAILED status.

    Only RUNNING executions can be finalized.
    """

    with pool.connection() as conn:
        execution = repository.update_execution_status(
            conn=conn,
            execution_id=execution_id,
            status=status,
            error_code=error_code,
            error_message=error_message,
        )

    if execution is None:
        logger.warning(
            "Execution could not be finalized. "
            "It may not exist or may already be completed."
        )

    return execution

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
        self._tool_timings: dict[UUID, tuple[str, float]] = {}

    def on_tool_start(
        self,
        serialized: dict[str, Any],
        input_str: str,
        *,
        run_id: UUID,
        **kwargs: Any,
    ) -> None:

        tool_name = serialized.get("name", "unknown_tool")
        self._tool_timings[run_id] = (tool_name, time.perf_counter())

        try:
            execution = start_execution(
                pool=self.pool,
                user_id=self.user_id,
                agent_name=tool_name,
                execution_type="TOOL",
                trace_id=self.trace_id,
                parent_execution_id=self.parent_execution_id,
                metadata={
                    "input_length": len(str(input_str))
                },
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
        tool_name, started = self._tool_timings.pop(run_id, ("unknown_tool", time.perf_counter()))
        record_tool_execution(
            tool_name=tool_name,
            status="SUCCESS",
            duration_seconds=time.perf_counter() - started,
        )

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
        tool_name, started = self._tool_timings.pop(run_id, ("unknown_tool", time.perf_counter()))
        record_tool_execution(
            tool_name=tool_name,
            status="FAILED",
            duration_seconds=time.perf_counter() - started,
            error_code="TOOL_EXECUTION_FAILED",
        )

        execution_id = self.tool_executions.pop(run_id, None)

        if execution_id is None:
            return

        try:
            finish_execution(
                pool=self.pool,
                execution_id=execution_id,
                status="FAILED",
                error_code="TOOL_EXECUTION_FAILED",
                error_message="Tool execution failed.",
            )
        except Exception:
            logger.exception("Could not record tool execution failure.")
