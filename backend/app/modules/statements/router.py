from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile, status
from psycopg import Connection

from app.core.dependencies import get_current_user
from app.db.connection import get_db_connection
from app.modules.auth.schema import UserResponse
from app.modules.statements.schema import StatementUploadResponse
from app.modules.statements.service import StatementService

router = APIRouter(prefix="/statements", tags=["Statements"])


def get_statement_service() -> StatementService:
    """Provide a StatementService instance for statement upload handlers."""
    return StatementService()


@router.post(
    "/upload",
    status_code=status.HTTP_201_CREATED,
    response_model=StatementUploadResponse,
    summary="Upload a bank statement",
    description=(
        "Upload and validate a CSV, XLSX, or PDF bank statement for the "
        "authenticated user without extracting or importing transactions."
    ),
)
def upload_statement(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[StatementService, Depends(get_statement_service)],
    file: Annotated[UploadFile | None, File(description="Bank statement file (.csv, .xlsx, .pdf)")] = None,
) -> StatementUploadResponse:
    """Accept, validate, store, and record a single bank statement upload."""
    return service.upload_statement(conn, current_user.id, file)
