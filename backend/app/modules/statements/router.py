from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from psycopg import Connection

from app.core.dependencies import get_current_user
from app.db.connection import get_db_connection
from app.modules.auth.schema import UserResponse
from app.modules.statements.schema import (
    StatementUploadFilterParams,
    StatementUploadMetadataResponse,
    StatementUploadResponse,
    StatementUploadStatusUpdate,
    StatementImportRequest,
    StatementImportResponse,
)
from app.modules.statements.parser.schemas import StatementParseResult
from app.modules.statements.service import StatementService
from app.schemas.enums import StatementUploadStatus
from app.schemas.pagination import PaginatedResponse, PaginationParams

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
        "authenticated user and optionally associate it with an owned account."
    ),
)
def upload_statement(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[StatementService, Depends(get_statement_service)],
    file: Annotated[UploadFile | None, File(description="Bank statement file (.csv, .xlsx, .pdf)")] = None,
    account_id: Annotated[UUID | None, Form(description="Optional financial account ID owned by the user")] = None,
) -> StatementUploadResponse:
    """Accept, validate, store, and record a single bank statement upload."""
    return service.upload_statement(conn, current_user.id, file, account_id=account_id)


@router.get(
    "",
    status_code=status.HTTP_200_OK,
    response_model=PaginatedResponse[StatementUploadMetadataResponse],
    summary="List statement uploads",
    description="Return paginated statement upload metadata owned by the authenticated user.",
)
def list_statement_uploads(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[StatementService, Depends(get_statement_service)],
    account_id: UUID | None = Query(default=None),
    upload_status: StatementUploadStatus | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedResponse[StatementUploadMetadataResponse]:
    """List statement upload metadata belonging to the authenticated user."""
    filters = StatementUploadFilterParams(
        account_id=account_id,
        upload_status=upload_status,
    )
    pagination = PaginationParams(page=page, page_size=page_size)
    return service.list_statement_uploads(conn, current_user.id, filters, pagination)


@router.get(
    "/{statement_upload_id}",
    status_code=status.HTTP_200_OK,
    response_model=StatementUploadMetadataResponse,
    summary="Get statement upload metadata",
    description="Retrieve metadata for a single statement upload owned by the user.",
)
def get_statement_upload(
    statement_upload_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[StatementService, Depends(get_statement_service)],
) -> StatementUploadMetadataResponse:
    """Retrieve statement upload metadata scoped to the authenticated user."""
    return service.get_statement_upload(conn, current_user.id, statement_upload_id)


@router.patch(
    "/{statement_upload_id}/status",
    status_code=status.HTTP_200_OK,
    response_model=StatementUploadMetadataResponse,
    summary="Update statement upload status",
    description="Transition the processing status of an owned statement upload.",
)
def update_statement_upload_status(
    statement_upload_id: UUID,
    payload: StatementUploadStatusUpdate,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[StatementService, Depends(get_statement_service)],
) -> StatementUploadMetadataResponse:
    """Transition upload_status for a statement upload owned by the user."""
    return service.update_upload_status(conn, current_user.id, statement_upload_id, payload)

@router.post("/{statement_upload_id}/process",
    status_code=status.HTTP_200_OK,
    summary="Process an uploaded bank statement",
)
def process_statement(
    statement_upload_id: UUID,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[StatementService, Depends(get_statement_service)],
) -> StatementParseResult:
    """Extract and normalize transactions from an owned statement."""
    return service.process_statement(
        conn,
        current_user.id,
        statement_upload_id,
    )

@router.post(
    "/{statement_upload_id}/import",
    status_code=status.HTTP_200_OK,
    response_model=StatementImportResponse,
    summary="Import transactions from a bank statement",
)
def import_statement(
    statement_upload_id: UUID,
    payload: StatementImportRequest,
    current_user: Annotated[UserResponse, Depends(get_current_user)],
    conn: Annotated[Connection, Depends(get_db_connection)],
    service: Annotated[StatementService, Depends(get_statement_service)],
) -> StatementImportResponse:
    """Detect duplicates and import valid transactions from an owned statement."""
    return service.import_statement(
        conn,
        current_user.id,
        statement_upload_id,
        payload,
    )