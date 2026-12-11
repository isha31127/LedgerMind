from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.enums import StatementFileType, StatementUploadStatus
from app.schemas.validators import RequestSchema


class StatementUploadCreate(BaseModel):
    """Internal DTO for inserting a validated statement_uploads row."""

    id: UUID
    user_id: UUID
    account_id: UUID | None = None
    file_name: str
    file_type: StatementFileType
    file_path: str
    upload_status: StatementUploadStatus
    total_transactions: int = 0


class StatementUploadMetadataResponse(BaseModel):
    """Public statement upload metadata persisted in statement_uploads."""

    id: UUID
    user_id: UUID
    account_id: UUID | None = None
    file_name: str
    file_type: StatementFileType
    upload_status: StatementUploadStatus
    total_transactions: int
    uploaded_at: datetime


class StatementUploadResponse(BaseModel):
    """Public response returned after accepting and validating a statement upload."""

    id: UUID
    account_id: UUID | None = None
    file_name: str
    file_type: StatementFileType
    file_size: int
    upload_status: StatementUploadStatus
    total_transactions: int
    uploaded_at: datetime
    message: str


class StatementUploadFilterParams(BaseModel):
    """Supported filter query parameters for listing statement uploads."""

    account_id: UUID | None = None
    upload_status: StatementUploadStatus | None = None


class StatementUploadStatusUpdate(RequestSchema):
    """Request schema for transitioning a statement upload's processing status."""

    upload_status: StatementUploadStatus
    total_transactions: int | None = Field(default=None, ge=0)
