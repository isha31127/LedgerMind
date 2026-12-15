
import logging
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
    Query,

)
from psycopg_pool import ConnectionPool
from app.modules.auth.schema import UserResponse
from app.core.dependencies import get_current_user, get_db_pool
from app.modules.advisor import service
from app.modules.advisor import repository
from app.modules.advisor.schema import (
    AdvisorChatRequest,
    AdvisorChatResponse,
    AdvisorMessageResponse,
    AdvisorSessionCreate,
    AdvisorSessionResponse,
    AdvisorSessionStatusUpdate,
)
from app.modules.advisor.service import chat_with_advisor
from app.modules.auth.schema import UserResponse

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/advisor",
    tags=["Financial Advisor"],
)


@router.post(
    "/sessions",
    status_code=status.HTTP_201_CREATED,
    response_model=AdvisorSessionResponse,
    summary="Create advisor session",
)
def create_advisor_session(
    payload: AdvisorSessionCreate,
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> AdvisorSessionResponse:
    """Create a new financial advisor conversation session."""

    try:
        with pool.connection() as conn:
            session = repository.create_session(
                conn=conn,
                user_id=current_user.id,
                session_title=payload.session_title,
            )

        return AdvisorSessionResponse(**session)

    except Exception:
        logger.exception("Failed to create advisor session.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create advisor session.",
        ) from None


@router.get(
    "/sessions",
    response_model=list[AdvisorSessionResponse],
    summary="Get advisor sessions",
)
def get_advisor_sessions(
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> list[AdvisorSessionResponse]:
    """Retrieve all advisor sessions belonging to the user."""

    try:
        with pool.connection() as conn:
            sessions = repository.get_user_sessions(
                conn=conn,
                user_id=current_user.id,
            )

        return [
            AdvisorSessionResponse(**session)
            for session in sessions
        ]

    except Exception:
        logger.exception("Failed to retrieve advisor sessions.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve advisor sessions.",
        ) from None


@router.get(
    "/sessions/{session_id}",
    response_model=AdvisorSessionResponse,
    summary="Get advisor session details",
)
def get_advisor_session(
    session_id: UUID,
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> AdvisorSessionResponse:
    """Retrieve one advisor session owned by the current user."""

    try:
        with pool.connection() as conn:
            session = repository.get_session(
                conn=conn,
                session_id=session_id,
                user_id=current_user.id,
            )

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Advisor session not found.",
            )

        return AdvisorSessionResponse(**session)

    except HTTPException:
        raise

    except Exception:
        logger.exception("Failed to retrieve advisor session.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve advisor session.",
        ) from None


@router.patch(
    "/sessions/{session_id}/status",
    response_model=AdvisorSessionResponse,
    summary="Update advisor session status",
)
def update_advisor_session_status(
    session_id: UUID,
    payload: AdvisorSessionStatusUpdate,
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> AdvisorSessionResponse:
    """Update the status of a session owned by the current user."""

    try:
        with pool.connection() as conn:
            session = repository.update_session_status(
                conn=conn,
                session_id=session_id,
                user_id=current_user.id,
                status=payload.status,
            )

        if session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Advisor session not found.",
            )

        return AdvisorSessionResponse(**session)

    except HTTPException:
        raise

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None

    except Exception:
        logger.exception("Failed to update advisor session status.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update advisor session status.",
        ) from None


@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[AdvisorMessageResponse],
    summary="Get advisor conversation messages",
)
def get_advisor_messages(
    session_id: UUID,
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> list[AdvisorMessageResponse]:
    """Retrieve messages from a session owned by the user."""

    try:
        with pool.connection() as conn:
            session = repository.get_session(
                conn=conn,
                session_id=session_id,
                user_id=current_user.id,
            )

            if session is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Advisor session not found.",
                )

            messages = repository.get_conversation_history(
                conn=conn,
                session_id=session_id,
                user_id=current_user.id,
                limit=100,
            )

        return [
            AdvisorMessageResponse(**message)
            for message in messages
        ]

    except HTTPException:
        raise

    except Exception:
        logger.exception("Failed to retrieve advisor messages.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve advisor messages.",
        ) from None


@router.post(
    "/chat",
    response_model=AdvisorChatResponse,
    summary="Chat with financial advisor",
)
def advisor_chat(
    payload: AdvisorChatRequest,
    pool: Annotated[ConnectionPool, Depends(get_db_pool)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
) -> AdvisorChatResponse:
    """Send a question to the AI financial advisor."""

    try:
        result = chat_with_advisor(
            pool=pool,
            user_id=current_user.id,
            question=payload.question,
            session_id=payload.session_id,
        )

        return AdvisorChatResponse(**result)

    except ValueError as exc:
        logger.warning("Advisor request validation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from None

    except Exception:
        logger.exception("Advisor chat request failed.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Financial advisor is temporarily unavailable.",
        ) from None

@router.get(
    "/executions",
    response_model=AdvisorExecutionListResponse,
)
def get_user_executions(
    current_user: Annotated[
        UserResponse,
        Depends(get_current_user),
    ],
    pool: Annotated[
        ConnectionPool,
        Depends(get_db_pool),
    ],
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    """
    Retrieve execution history for the authenticated user.
    """

    return service.list_user_executions(
        pool=pool,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )
@router.get(
    "/executions/{execution_id}",
    response_model=AdvisorExecutionResponse,
)
def get_execution(
    execution_id: UUID,
    current_user: Annotated[
        UserResponse,
        Depends(get_current_user),
    ],
    pool: Annotated[
        ConnectionPool,
        Depends(get_db_pool),
    ],
):
    """
    Retrieve one execution belonging to the authenticated user.
    """

    execution = service.get_execution_status(
        pool=pool,
        user_id=current_user.id,
        execution_id=execution_id,
    )

    if execution is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Execution not found.",
        )

    return execution
@router.get(
    "/executions/trace/{trace_id}",
    response_model=list[AdvisorExecutionResponse],
)
def get_execution_trace(
    trace_id: str,
    current_user: Annotated[
        UserResponse,
        Depends(get_current_user),
    ],
    pool: Annotated[
        ConnectionPool,
        Depends(get_db_pool),
    ],
):
    """
    Retrieve all executions associated with a workflow trace.
    """

    try:
        return service.get_trace_executions(
            pool=pool,
            user_id=current_user.id,
            trace_id=trace_id,
        )

    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid trace ID.",
        )

