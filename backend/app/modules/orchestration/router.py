
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException

from app.core.dependencies import (
    get_current_user,
    get_db_pool,
)
from app.core.observability import get_trace_id

from app.modules.orchestration.schema import (
    OrchestrationRequest,
    OrchestrationResponse,
)

router = APIRouter(
    prefix="/orchestration",
    tags=["Agent Orchestration"],
)


@router.post(
    "/execute",
    response_model=OrchestrationResponse,
)
async def execute_workflow(
    request: OrchestrationRequest,
    current_user=Depends(get_current_user),
    db_pool=Depends(get_db_pool),
):

    try:
        # The application-level orchestrator must be
        # constructed with the registered agent adapters.
        from app.modules.orchestration.dependencies import (
            get_orchestrator,
        )

        orchestrator = get_orchestrator(db_pool)

        return await orchestrator.execute_workflow(
            user_id=UUID(str(current_user["id"])),
            message=request.message,
            input_data=request.input_data,
            agents=request.agents,
            trace_id=get_trace_id(),
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Agent orchestration failed",
        )
