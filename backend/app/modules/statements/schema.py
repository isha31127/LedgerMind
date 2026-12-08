from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.enums import StatementFileType, StatementUploadStatus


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


class StatementUploadResponse(BaseModel):
    """Public response returned after accepting and validating a statement upload."""

    id: UUID
    file_name: str
    file_type: StatementFileType
    file_size: int
    upload_status: StatementUploadStatus
    total_transactions: int
    uploaded_at: datetime
    message: str
