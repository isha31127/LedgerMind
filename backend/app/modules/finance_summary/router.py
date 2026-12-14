
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from psycopg import Connection

from app.core.dependencies import get_current_user
from app.db.connection import get_db_connection
from app.modules.auth.schema import UserResponse
from app.modules.financial_summary.schema import FinancialSummaryResponse
from app.modules.financial_summary.service import FinancialSummaryService


router = APIRouter(
    prefix="/financial-summary",
    tags=["Financial Summary"],
)

service = FinancialSummaryService()


@router.get(
    "",
    response_model=FinancialSummaryResponse,
)
def generate_financial_summary(
    start_date: Annotated[date, Query(description="Start date of the reporting period")],
    end_date: Annotated[date, Query(description="End date of the reporting period")],
    conn: Annotated[Connection, Depends(get_db_connection)],
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    return service.generate_summary(
        conn,
        current_user.id,
        start_date,
        end_date,
    )
