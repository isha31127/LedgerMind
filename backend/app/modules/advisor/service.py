
import logging
from uuid import UUID, uuid4

from psycopg_pool import ConnectionPool

from app.modules.advisor import repository
from app.modules.advisor.workflow import run_advisor_workflow
from app.observability.execution_tracker import (
    ExecutionTrackingCallbackHandler,
    finish_execution,
    start_execution,
)

logger = logging.getLogger(__name__)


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
    trace_id = uuid4().hex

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

    try:
        # 5. Run the LangGraph workflow.
        answer = run_advisor_workflow(
            history=history,
            tools=tools or [],
            callbacks=[callback_handler],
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

        return {
            "session_id": session_id,
            "trace_id": trace_id,
            "answer": answer,
        }

    except Exception as exc:
        logger.exception("Advisor workflow execution failed.")

        finish_execution(
            pool=pool,
            execution_id=execution_id,
            status="FAILED",
            error_code=type(exc).__name__,
            error_message="Advisor execution failed.",
        )

        raise
