
import logging
import time
from uuid import UUID, uuid4

from psycopg_pool import ConnectionPool

from app.core.observability import get_trace_id
from app.modules.advisor import repository
from app.modules.advisor.workflow import run_advisor_workflow
from app.observability.execution_tracker import (
    ExecutionTrackingCallbackHandler,
    finish_execution,
    start_execution,
)
from app.observability.metrics import (
    agent_execution_in_progress,
    record_agent_execution,
)
from app.observability.tracing import start_span
from app.modules.advisor.schema import (
    AdvisorExecutionResponse,
    AdvisorExecutionListResponse,
)

logger = logging.getLogger(__name__)

def get_execution_status(
    pool: ConnectionPool,
    user_id: UUID,
    execution_id: UUID,
) -> AdvisorExecutionResponse | None:
    """
    Retrieve an execution belonging to the authenticated user.
    """

    with pool.connection() as conn:
        execution = repository.get_execution(
            conn=conn,
            execution_id=execution_id,
            user_id=user_id,
        )

    if execution is None:
        return None

    return AdvisorExecutionResponse.model_validate(execution)

def list_user_executions(
    pool: ConnectionPool,
    user_id: UUID,
    limit: int = 50,
    offset: int = 0,
) -> AdvisorExecutionListResponse:
    """
    Retrieve paginated execution history for an authenticated user.
    """

    with pool.connection() as conn:
        executions = repository.get_user_executions(
            conn=conn,
            user_id=user_id,
            limit=limit,
            offset=offset,
        )

        total = repository.count_user_executions(
            conn=conn,
            user_id=user_id,
        )

    execution_responses = [
        AdvisorExecutionResponse.model_validate(execution)
        for execution in executions
    ]

    return AdvisorExecutionListResponse(
        executions=execution_responses,
        total=total,
    )




def chat_with_advisor(
    pool: ConnectionPool,
    user_id: UUID,
    question: str,
    session_id: UUID | None = None,
    tools: list | None = None,
) -> dict:

    # 1. Create or retrieve the user's session.
    with pool.connection() as conn:

        if session_id is None:
            session = repository.create_session(
                conn=conn,
                user_id=user_id,
            )
        else:
            session = repository.get_session(
                conn=conn,
                session_id=session_id,
                user_id=user_id,
            )

        if session is None:
            raise ValueError("Advisor session not found.")

        # Only active sessions can receive new messages.
        if session["status"] != "active":
            raise ValueError(
                "Cannot send messages to an archived or closed session."
            )

        session_id = session["id"]

        # 2. Save the user's question.
        saved_message = repository.create_message(
            conn=conn,
            session_id=session_id,
            user_id=user_id,
            role="user",
            content=question,
        )

        if saved_message is None:
            raise ValueError("Unable to save advisor message.")

        # 3. Load recent conversation history.
        history = repository.get_conversation_history(
            conn=conn,
            session_id=session_id,
            user_id=user_id,
            limit=20,
        )

    # 4. Start the parent agent execution.
    started = time.perf_counter()
    agent_execution_in_progress.inc(agent_name="financial_advisor")
    with start_span(
        "agent.financial_advisor",
        component="advisor",
        attributes={"agent.name": "financial_advisor", "session_id": str(session_id)},
    ):
        trace_id = get_trace_id() or uuid4().hex

        execution = start_execution(
            pool=pool,
            user_id=user_id,
            agent_name="financial_advisor",
            execution_type="AGENT",
            trace_id=trace_id,
            metadata={"session_id": str(session_id)},
        )

        execution_id = execution["id"]

        callback_handler = ExecutionTrackingCallbackHandler(
            pool=pool,
            user_id=user_id,
            trace_id=trace_id,
            parent_execution_id=execution_id,
        )

        # 6. Save the assistant response with its execution reference.
        with pool.connection() as conn:
            saved_response = repository.create_message(
                conn=conn,
                session_id=session_id,
                user_id=user_id,
                role="assistant",
                content=answer,
                agent_name="financial_advisor",
                execution_id=execution_id,
            )

            # 6. Save the assistant's response.
            with pool.connection() as conn:
                saved_response = repository.create_message(
                    conn=conn,
                    session_id=session_id,
                    user_id=user_id,
                    role="assistant",
                    content=answer,
                    agent_name="financial_advisor",
                )

                if saved_response is None:
                    raise ValueError(
                        "Unable to save advisor response."
                    )

            # 7. Mark parent execution successful.
            finish_execution(
                pool=pool,
                execution_id=execution_id,
                status="SUCCESS",
            )
            record_agent_execution(
                agent_name="financial_advisor",
                execution_type="AGENT",
                status="SUCCESS",
                duration_seconds=time.perf_counter() - started,
            )

            return {
                "session_id": session_id,
                "trace_id": trace_id,
                "answer": answer,
            }

        except Exception:
            logger.exception("Advisor execution failed")
            finish_execution(
                pool=pool,
                execution_id=execution["id"],
                status="FAILED",
                error_code="ADVISOR_EXECUTION_FAILED",
                error_message="Advisor execution failed.",
            )
            record_agent_execution(
                agent_name="financial_advisor",
                execution_type="AGENT",
                status="FAILED",
                duration_seconds=time.perf_counter() - started,
                error_code="ADVISOR_EXECUTION_FAILED",
            )
            raise
        finally:
            agent_execution_in_progress.dec(agent_name="financial_advisor")

def get_trace_executions(
    pool: ConnectionPool,
    user_id: UUID,
    trace_id: str,
) -> list[AdvisorExecutionResponse]:
    """
    Retrieve all executions associated with a workflow trace.
    """

    if not trace_id or len(trace_id) > 64:
        raise ValueError("Invalid trace ID.")

    with pool.connection() as conn:
        executions = repository.get_trace_executions(
            conn=conn,
            trace_id=trace_id,
            user_id=user_id,
        )

    return [
        AdvisorExecutionResponse.model_validate(execution)
        for execution in executions
    ]
