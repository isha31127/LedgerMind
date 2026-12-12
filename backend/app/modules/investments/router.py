
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from psycopg import Connection

from app.core.dependencies import get_current_user, get_db_connection
from app.modules.auth.schema import UserResponse
from app.modules.investments.schema import (
    InvestmentResearchCreate,
    InvestmentResearchFilters,
    InvestmentResearchListResponse,
    InvestmentResearchResponse,
)
from app.modules.investments.service import (
    InvestmentDatabaseError,
    InvestmentResearchNotFoundError,
    InvestmentResearchService,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/investments/research",
    tags=["Investment Research"],
)

service = InvestmentResearchService()


@router.post(
    "",
    response_model=InvestmentResearchResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_research(
    payload: InvestmentResearchCreate,
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    try:
        return service.create_research(
            conn=conn,
            user_id=current_user.id,
            payload=payload,
        )
    except InvestmentDatabaseError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create investment research record.",
        ) from None


@router.get(
    "",
    response_model=InvestmentResearchListResponse,
    status_code=status.HTTP_200_OK,
)
def list_research(
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    filters: Annotated[InvestmentResearchFilters, Depends()],
):
    if (
        filters.start_date is not None
        and filters.end_date is not None
        and filters.start_date > filters.end_date
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="start_date cannot be later than end_date.",
        )

    try:
        return service.list_research(
            conn=conn,
            user_id=current_user.id,
            filters=filters,
        )
    except InvestmentDatabaseError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve investment research records.",
        ) from None


@router.get(
    "/{research_id}",
    response_model=InvestmentResearchResponse,
    status_code=status.HTTP_200_OK,
)
def get_research(
    research_id: UUID,
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    try:
        return service.get_research(
            conn=conn,
            research_id=research_id,
            user_id=current_user.id,
        )
    except InvestmentResearchNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Investment research record not found.",
        ) from None
    except InvestmentDatabaseError:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve investment research record.",
        ) from None
