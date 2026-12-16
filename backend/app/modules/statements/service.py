import csv
from dataclasses import dataclass
import io
import logging
from pathlib import Path
import re
from uuid import UUID, uuid4
import zipfile
from datetime import datetime, time, timezone

from pydantic import ValidationError
from fastapi import UploadFile
import psycopg
from psycopg import Connection

from app.core.config import settings
from app.modules.transactions.repository import TransactionRepository
from app.modules.transactions.schema import TransactionCreate
from app.schemas.enums import TransactionSource
from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import (
    AppError,
    BusinessValidationError,
    PayloadTooLargeError,
    ResourceNotFoundError,
    StorageOperationError,
    UnsupportedMediaTypeError,
)
from app.modules.accounts.repository import AccountRepository
from app.modules.audit.service import AuditService
from app.modules.statements.repository import StatementRepository
from app.modules.statements.schema import (
    StatementUploadCreate,
    StatementUploadFilterParams,
    StatementUploadMetadataResponse,
    StatementUploadResponse,
    StatementUploadStatusUpdate,
    StatementImportRequest,
    StatementImportResponse,
)
from app.modules.statements.parser.dispatcher import (
    extract_statement_rows,
    normalize_statement_rows,
)
from app.modules.statements.parser.schemas import StatementParseResult
from app.modules.statements.processing_log_repository import (
    StatementProcessingLogRepository,
)
from app.schemas.enums import StatementFileType, StatementUploadStatus
from app.schemas.pagination import PaginatedResponse, PaginationParams

logger = logging.getLogger(__name__)

_READ_CHUNK_SIZE = 64 * 1024
_MAX_FILENAME_LENGTH = 255
_PDF_MAGIC = b"%PDF-"
_ZIP_MAGIC = b"PK\x03\x04"

_ALLOWED_FORMAT_SPECS: dict[str, tuple[StatementFileType, frozenset[str]]] = {
    ".csv": (StatementFileType.CSV, frozenset({"text/csv"})),
    ".xlsx": (
        StatementFileType.XLSX,
        frozenset(
            {
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            }
        ),
    ),
    ".pdf": (StatementFileType.PDF, frozenset({"application/pdf"})),
}


@dataclass(frozen=True)
class ValidatedStatementFile:
    """Validated file metadata and content ready for storage and DB persistence."""

    safe_filename: str
    extension: str
    file_type: StatementFileType
    file_size: int
    content: bytes


def _sanitize_filename(raw_filename: str | None) -> str:
    """Validate and sanitize an uploaded filename without keeping path components."""
    if raw_filename is None or not raw_filename.strip():
        raise BusinessValidationError("Uploaded filename is required.")
    if "\x00" in raw_filename:
        raise BusinessValidationError("Uploaded filename contains invalid characters.")

    normalized_slashes = raw_filename.replace("\\", "/")
    segments = [segment for segment in normalized_slashes.split("/") if segment]
    if not segments or ".." in segments:
        raise BusinessValidationError("Uploaded filename is invalid.")

    basename = segments[-1].strip()
    if basename in {"", ".", ".."}:
        raise BusinessValidationError("Uploaded filename is invalid.")

    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", basename).strip()
    if not cleaned or cleaned in {".", ".."}:
        raise BusinessValidationError("Uploaded filename is invalid.")

    if len(cleaned) > _MAX_FILENAME_LENGTH:
        suffix = Path(cleaned).suffix
        stem_budget = _MAX_FILENAME_LENGTH - len(suffix)
        if stem_budget <= 0:
            raise BusinessValidationError("Uploaded filename is invalid.")
        cleaned = f"{Path(cleaned).stem[:stem_budget]}{suffix}"
    return cleaned


def _normalize_mime_type(content_type: str | None) -> str:
    """Normalize Content-Type by stripping optional parameters such as charset."""
    if not content_type:
        return ""
    return content_type.split(";", 1)[0].strip().lower()


def _validate_csv_content(content: bytes) -> None:
    """Ensure CSV payload is decodable text with at least one parsed row and no binary signatures."""
    if content.startswith(_PDF_MAGIC) or content.startswith(_ZIP_MAGIC):
        raise UnsupportedMediaTypeError(
            "File content signature does not match the declared CSV format."
        )
    if b"\x00" in content:
        raise UnsupportedMediaTypeError(
            "Binary content is not valid for a CSV statement upload."
        )
    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BusinessValidationError(
            "Malformed CSV file: content must be valid UTF-8 text."
        ) from exc

    reader = csv.reader(io.StringIO(decoded))
    has_non_empty_row = any(any(cell.strip() for cell in row) for row in reader)
    if not has_non_empty_row:
        raise BusinessValidationError("Malformed CSV file: no transaction rows found.")


def _validate_xlsx_content(content: bytes) -> None:
    """Verify OOXML ZIP signature and core workbook entries without external parsers."""
    if not content.startswith(_ZIP_MAGIC):
        raise UnsupportedMediaTypeError(
            "File content signature does not match the declared XLSX format."
        )
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile as exc:
        raise BusinessValidationError(
            "Malformed XLSX file: invalid workbook archive."
        ) from exc

    has_content_types = "[Content_Types].xml" in names
    has_workbook = any(name.startswith("xl/") for name in names)
    if not (has_content_types and has_workbook):
        raise UnsupportedMediaTypeError(
            "File archive structure does not match a valid XLSX workbook."
        )


def _validate_pdf_content(content: bytes) -> None:
    """Verify PDF magic header and ensure payload is not truncated to header only."""
    if not content.startswith(_PDF_MAGIC):
        raise UnsupportedMediaTypeError(
            "File content signature does not match the declared PDF format."
        )
    if len(content.strip()) <= len(_PDF_MAGIC):
        raise BusinessValidationError("Malformed PDF file: document body is empty.")


def _read_bounded_bytes(upload_file: UploadFile, max_bytes: int) -> bytes:
    """Read uploaded stream up to max_bytes + 1 to enforce size limit safely."""
    upload_file.file.seek(0)
    buffer = bytearray()
    while True:
        chunk = upload_file.file.read(_READ_CHUNK_SIZE)
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > max_bytes:
            raise PayloadTooLargeError(
                f"Statement file exceeds maximum allowed size of {max_bytes} bytes."
            )
    return bytes(buffer)


def validate_uploaded_statement(
    upload_file: UploadFile | None,
    *,
    max_file_size_bytes: int,
) -> ValidatedStatementFile:
    """Validate presence, filename, extension, MIME type, size, and file signature."""
    if upload_file is None:
        raise BusinessValidationError("Statement file is required.")

    safe_filename = _sanitize_filename(upload_file.filename)
    extension = Path(safe_filename).suffix.lower()
    format_spec = _ALLOWED_FORMAT_SPECS.get(extension)
    if format_spec is None:
        raise UnsupportedMediaTypeError(
            "Unsupported file type. Allowed formats: .csv, .xlsx, .pdf."
        )

    file_type, allowed_mimes = format_spec
    mime_type = _normalize_mime_type(upload_file.content_type)
    if mime_type not in allowed_mimes:
        raise UnsupportedMediaTypeError(
            f"Unsupported MIME type for {file_type.value} file."
        )

    content = _read_bounded_bytes(upload_file, max_file_size_bytes)
    if not content:
        raise BusinessValidationError("Uploaded statement file must not be empty.")

    if file_type == StatementFileType.CSV:
        _validate_csv_content(content)
    elif file_type == StatementFileType.XLSX:
        _validate_xlsx_content(content)
    elif file_type == StatementFileType.PDF:
        _validate_pdf_content(content)

    return ValidatedStatementFile(
        safe_filename=safe_filename,
        extension=extension,
        file_type=file_type,
        file_size=len(content),
        content=content,
    )


class LocalStatementStorage:
    """Private filesystem storage scoped beneath the configured upload directory."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self._base_dir = (base_dir or settings.statement_upload_dir).resolve()

    def save(
        self,
        *,
        user_id: UUID,
        statement_id: UUID,
        extension: str,
        content: bytes,
    ) -> tuple[str, Path]:
        """Persist bytes using UUID path and return relative storage key and target path."""
        relative_key = f"{user_id}/{statement_id}{extension}"
        target_path = (self._base_dir / str(user_id) / f"{statement_id}{extension}").resolve()
        if not target_path.is_relative_to(self._base_dir):
            raise StorageOperationError("Invalid internal storage path resolved.")

        try:
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_bytes(content)
        except OSError as exc:
            target_path.unlink(missing_ok=True)
            logger.error(
                "Failed to persist statement upload %s for user %s: %s",
                statement_id,
                user_id,
                type(exc).__name__,
            )
            raise StorageOperationError() from None

        return relative_key, target_path

    def delete(self, target_path: Path) -> None:
        """Best-effort cleanup of a stored statement file after a failed DB write."""
        try:
            target_path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning(
                "Failed to clean up orphaned upload file after rollback: %s",
                type(exc).__name__,
            )
    
    def read(self, relative_key: str) -> bytes:
        """Read a stored statement file using a validated relative storage key."""
        target_path = (self._base_dir / relative_key).resolve()

        if not target_path.is_relative_to(self._base_dir):
            raise StorageOperationError("Invalid internal storage path.")

        try:
            return target_path.read_bytes()
        except OSError:
            raise StorageOperationError(
                "Unable to read the stored statement file."
            ) from None



_ALLOWED_STATUS_TRANSITIONS: dict[
    StatementUploadStatus, frozenset[StatementUploadStatus]
] = {
    StatementUploadStatus.UPLOADED: frozenset(
        {
            StatementUploadStatus.VALIDATING,
            StatementUploadStatus.VALIDATED,
            StatementUploadStatus.FAILED,
        }
    ),
    StatementUploadStatus.VALIDATING: frozenset(
        {
            StatementUploadStatus.VALIDATED,
            StatementUploadStatus.FAILED,
        }
    ),
    StatementUploadStatus.VALIDATED: frozenset(
        {
            StatementUploadStatus.PROCESSING,
            StatementUploadStatus.FAILED,
        }
    ),
    StatementUploadStatus.PROCESSING: frozenset(
        {
            StatementUploadStatus.COMPLETED,
            StatementUploadStatus.PARTIALLY_COMPLETED,
            StatementUploadStatus.FAILED,
        }
    ),
    StatementUploadStatus.PARTIALLY_COMPLETED: frozenset(
        {
            StatementUploadStatus.PROCESSING,
            StatementUploadStatus.COMPLETED,
            StatementUploadStatus.FAILED,
        }
    ),
    StatementUploadStatus.FAILED: frozenset(
        {
            StatementUploadStatus.VALIDATING,
            StatementUploadStatus.PROCESSING,
        }
    ),
    StatementUploadStatus.COMPLETED: frozenset(),
}


class StatementService:
    """Validation, storage, and metadata persistence for bank statement uploads."""

    def __init__(
        self,
        repository: StatementRepository | None = None,
        storage: LocalStatementStorage | None = None,
        max_file_size_bytes: int | None = None,
        account_repository: AccountRepository | None = None,
        audit_service: AuditService | None = None,
    ) -> None:
        self._repo = repository or StatementRepository()
        self._account_repo = account_repository or AccountRepository()
        self._storage = storage or LocalStatementStorage()
        self._processing_log_repo = StatementProcessingLogRepository()
        self._audit = audit_service or AuditService()
        self._transaction_repo = TransactionRepository()
        self._max_file_size_bytes = (
            max_file_size_bytes
            if max_file_size_bytes is not None
            else settings.max_statement_file_size_bytes
        )

    def _validate_owned_account(
        self,
        conn: Connection,
        user_id: UUID,
        account_id: UUID | None,
    ) -> None:
        """Ensure an optional associated account exists and belongs to user_id."""
        if account_id is None:
            return
        try:
            account = self._account_repo.get_by_id_and_user(conn, account_id, user_id)
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        if account is None:
            raise ResourceNotFoundError("Account not found.")

    def upload_statement(
        self,
        conn: Connection,
        user_id: UUID,
        upload_file: UploadFile | None,
        *,
        account_id: UUID | None = None,
    ) -> StatementUploadResponse:
        """Validate, store, and record metadata for a single bank statement upload."""
        validated = validate_uploaded_statement(
            upload_file,
            max_file_size_bytes=self._max_file_size_bytes,
        )
        self._validate_owned_account(conn, user_id, account_id)

        statement_upload_id = uuid4()
        relative_path, stored_path = self._storage.save(
            user_id=user_id,
            statement_id=statement_upload_id,
            extension=validated.extension,
            content=validated.content,
        )

        create_payload = StatementUploadCreate(
            id=statement_upload_id,
            user_id=user_id,
            account_id=account_id,
            file_name=validated.safe_filename,
            file_type=validated.file_type,
            file_path=relative_path,
            upload_status=StatementUploadStatus.VALIDATED,
            total_transactions=0,
        )

        try:
            row = self._repo.create(conn, create_payload)
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="STATEMENT_UPLOADED",
                resource_type="STATEMENT_UPLOAD",
                resource_id=row["id"],
                metadata={
                    "file_type": row["file_type"],
                    "file_size": validated.file_size,
                    "has_account_id": account_id is not None,
                },
            )
            conn.commit()
        except AppError:
            conn.rollback()
            self._storage.delete(stored_path)
            raise
        except psycopg.Error as exc:
            conn.rollback()
            self._storage.delete(stored_path)
            raise map_psycopg_error(exc) from None
        except Exception:
            conn.rollback()
            self._storage.delete(stored_path)
            raise

        logger.info(
            "Statement upload %s stored for user %s (account=%s, type=%s, size=%d, status=%s)",
            row["id"],
            user_id,
            account_id,
            row["file_type"],
            validated.file_size,
            row["upload_status"],
        )

        return StatementUploadResponse(
            id=row["id"],
            account_id=row["account_id"],
            file_name=row["file_name"],
            file_type=row["file_type"],
            file_size=validated.file_size,
            upload_status=row["upload_status"],
            total_transactions=row["total_transactions"],
            uploaded_at=row["uploaded_at"],
            message=(
                "Statement file uploaded and validated successfully. "
                "Transaction extraction will run in a future processing stage."
            ),
        )

    def list_statement_uploads(
        self,
        conn: Connection,
        user_id: UUID,
        filters: StatementUploadFilterParams,
        pagination: PaginationParams,
    ) -> PaginatedResponse[StatementUploadMetadataResponse]:
        """List paginated statement upload metadata belonging to user_id."""
        try:
            rows, total = self._repo.list_by_user(
                conn,
                user_id,
                filters=filters,
                limit=pagination.limit,
                offset=pagination.offset,
            )
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        items = [StatementUploadMetadataResponse.model_validate(row) for row in rows]
        return PaginatedResponse.create(
            items=items,
            total=total,
            page=pagination.page,
            page_size=pagination.page_size,
        )

    def get_statement_upload(
        self,
        conn: Connection,
        user_id: UUID,
        statement_upload_id: UUID,
    ) -> StatementUploadMetadataResponse:
        """Retrieve a single statement upload metadata record owned by user_id."""
        try:
            row = self._repo.get_by_id_and_user(conn, statement_upload_id, user_id)
        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
        if row is None:
            raise ResourceNotFoundError("Statement upload not found.")
        return StatementUploadMetadataResponse.model_validate(row)

    def update_upload_status(
        self,
        conn: Connection,
        user_id: UUID,
        statement_upload_id: UUID,
        payload: StatementUploadStatusUpdate,
    ) -> StatementUploadMetadataResponse:
        """Validate lifecycle transition and persist updated upload_status."""
        existing = self.get_statement_upload(conn, user_id, statement_upload_id)
        allowed_targets = _ALLOWED_STATUS_TRANSITIONS[existing.upload_status]
        if payload.upload_status not in allowed_targets:
            raise BusinessValidationError(
                f"Cannot transition statement upload status from "
                f"'{existing.upload_status.value}' to '{payload.upload_status.value}'."
            )

        try:
            updated = self._repo.update_status(
                conn,
                statement_upload_id,
                user_id,
                payload.upload_status,
                total_transactions=payload.total_transactions,
            )
            if updated is None:
                raise ResourceNotFoundError("Statement upload not found.")
            self._audit.record_audit_log(
                conn,
                actor_user_id=user_id,
                action="STATEMENT_STATUS_UPDATED",
                resource_type="STATEMENT_UPLOAD",
                resource_id=statement_upload_id,
                metadata={
                    "from_status": existing.upload_status.value,
                    "to_status": payload.upload_status.value,
                },
            )
            conn.commit()
        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None

        logger.info(
            "Statement upload %s transitioned status %s -> %s for user %s",
            statement_upload_id,
            existing.upload_status.value,
            payload.upload_status.value,
            user_id,
        )
        return StatementUploadMetadataResponse.model_validate(updated)
    
    def process_statement(
        self,
        conn: Connection,
        user_id: UUID,
        statement_upload_id: UUID,
    ) -> StatementParseResult:
        """Extract and normalize transactions from an owned statement."""

        # 1. Retrieve the user's statement.
        try:
            statement = self._repo.get_processing_record_by_id_and_user(
                conn, statement_upload_id, user_id
            )
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None

        if statement is None:
            raise ResourceNotFoundError("Statement upload not found.")

        if statement["upload_status"] != StatementUploadStatus.VALIDATED:
            raise BusinessValidationError(
                "Only validated statements can be processed."
            )

        # 2. Mark the statement as processing.
        try:
            updated = self._repo.update_status(
                conn,
                statement_upload_id,
                user_id,
                StatementUploadStatus.PROCESSING,
            )

            if updated is None:
                raise ResourceNotFoundError("Statement upload not found.")

            conn.commit()

        except AppError:
            conn.rollback()
            raise
        except psycopg.Error as exc:
            conn.rollback()
            raise map_psycopg_error(exc) from None

        active_log_id = None

        try:
            # 3. Read the original stored file.
            content = self._storage.read(statement["file_path"])
            file_type = StatementFileType(statement["file_type"])

            # 4. Extraction stage.
            active_log_id = self._processing_log_repo.create_stage_log(
                conn, statement_upload_id, "extraction"
            )
            conn.commit()

            raw_rows = extract_statement_rows(content, file_type)

            self._processing_log_repo.complete_stage_log(
                conn,
                active_log_id,
                status="completed",
                total_records=len(raw_rows),
                successful_records=len(raw_rows),
                failed_records=0,
            )
            conn.commit()
            active_log_id = None

            # 5. Normalization stage.
            active_log_id = self._processing_log_repo.create_stage_log(
                conn, statement_upload_id, "normalization"
            )
            conn.commit()

            result = normalize_statement_rows(raw_rows, file_type)

            self._processing_log_repo.complete_stage_log(
                conn,
                active_log_id,
                status="completed",
                total_records=result.total_rows,
                successful_records=result.successful_rows,
                failed_records=result.failed_rows,
            )
            conn.commit()
            active_log_id = None

            logger.info(
                "Statement %s processed: total=%d successful=%d failed=%d",
                statement_upload_id,
                result.total_rows,
                result.successful_rows,
                result.failed_rows,
            )

            return result

        except Exception as exc:
            conn.rollback()

            # 6. Try to mark the active processing stage as failed.
            if active_log_id is not None:
                try:
                    self._processing_log_repo.complete_stage_log(
                        conn,
                        active_log_id,
                        status="failed",
                        total_records=0,
                        successful_records=0,
                        failed_records=0,
                        error_message="Statement processing stage failed.",
                    )
                    conn.commit()

                except Exception:
                    conn.rollback()
                    logger.exception(
                        "Failed to update processing log for statement %s",
                        statement_upload_id,
                    )

            # 7. Independently mark the statement upload as failed.
            try:
                self._repo.update_status(
                    conn,
                    statement_upload_id,
                    user_id,
                    StatementUploadStatus.FAILED,
                )
                conn.commit()

            except Exception:
                conn.rollback()
                logger.exception(
                    "Failed to persist failure status for statement %s",
                    statement_upload_id,
                )

            # 8. Preserve known application and database errors.
            if isinstance(exc, AppError):
                raise

            if isinstance(exc, psycopg.Error):
                raise map_psycopg_error(exc) from None

            logger.exception(
                "Statement processing failed for upload %s",
                statement_upload_id,
            )

            raise BusinessValidationError(
                "Statement processing failed. Please verify the uploaded file."
            ) from None
    
    def import_statement(
        self,
        conn: Connection,
        user_id: UUID,
        statement_upload_id: UUID,
        payload: StatementImportRequest,
    ) -> StatementImportResponse:
        """Import valid, non-duplicate transactions from an owned statement."""

        statement = self._repo.get_processing_record_by_id_and_user(
            conn, statement_upload_id, user_id
        )
        if statement is None:
            raise ResourceNotFoundError("Statement upload not found.")

        current_status = StatementUploadStatus(statement["upload_status"])
        allowed_statuses = {
            StatementUploadStatus.VALIDATED,
            StatementUploadStatus.PROCESSING,
            StatementUploadStatus.FAILED,
            StatementUploadStatus.PARTIALLY_COMPLETED,
        }
        if current_status not in allowed_statuses:
            raise BusinessValidationError(
                "This statement cannot be imported in its current status."
            )

        account_id = payload.account_id or statement["account_id"]
        if account_id is None:
            raise BusinessValidationError(
                "An account must be associated with the statement before import."
            )

        self._validate_owned_account(conn, user_id, account_id)

        active_log_id = None

        try:
            self._repo.update_status(
                conn,
                statement_upload_id,
                user_id,
                StatementUploadStatus.PROCESSING,
            )
            conn.commit()

            # Re-run the existing parser; parsed rows are not persisted by LM-26.
            content = self._storage.read(statement["file_path"])
            file_type = StatementFileType(statement["file_type"])
            raw_rows = extract_statement_rows(content, file_type)
            result = normalize_statement_rows(raw_rows, file_type)

            # Duplicate detection stage.
            active_log_id = self._processing_log_repo.create_stage_log(
                conn, statement_upload_id, "duplicate_detection"
            )
            conn.commit()

            candidates = []
            duplicate_rows = 0

            for item in result.transactions:
                is_duplicate = self._transaction_repo.duplicate_exists(
                    conn,
                    user_id=user_id,
                    account_id=account_id,
                    transaction_date=item.transaction_date,
                    amount=item.amount,
                    transaction_type=item.transaction_type,
                    description=item.description,
                )
                if is_duplicate:
                    duplicate_rows += 1
                else:
                    candidates.append(item)

            self._processing_log_repo.complete_stage_log(
                conn,
                active_log_id,
                status="completed",
                total_records=len(result.transactions),
                successful_records=len(result.transactions),
                failed_records=result.failed_rows,
            )
            conn.commit()
            active_log_id = None

            # Transaction import stage.
            active_log_id = self._processing_log_repo.create_stage_log(
                conn, statement_upload_id, "import"
            )
            conn.commit()

            imported_rows = 0
            failed_rows = result.failed_rows

            for item in candidates:
                try:
                    transaction = TransactionCreate(
                        user_id=user_id,
                        account_id=account_id,
                        statement_id=statement_upload_id,
                        category_id=None,
                        amount=item.amount,
                        transaction_type=item.transaction_type,
                        merchant=None,
                        description=item.description,
                        transaction_date=datetime.combine(
                            item.transaction_date,
                            time.min,
                            tzinfo=timezone.utc,
                        ),
                        source=TransactionSource(file_type.value),
                    )
                except ValidationError:
                    failed_rows += 1
                    continue

                self._transaction_repo.create(conn, transaction)
                imported_rows += 1

            processed_rows = imported_rows + duplicate_rows

            if processed_rows > 0 and failed_rows == 0:
                final_status = StatementUploadStatus.COMPLETED
            elif processed_rows > 0:
                final_status = StatementUploadStatus.PARTIALLY_COMPLETED
            else:
                final_status = StatementUploadStatus.FAILED
                
            total_imported = self._transaction_repo.count_by_statement(
                conn, statement_upload_id, user_id
            )

            self._processing_log_repo.complete_stage_log(
                conn,
                active_log_id,
                status="completed",
                total_records=len(result.transactions),
                successful_records=processed_rows,
                failed_records=failed_rows,
            )

            self._repo.update_status(
                conn,
                statement_upload_id,
                user_id,
                final_status,
                total_transactions=total_imported,
            )
            conn.commit()
            active_log_id = None

            return StatementImportResponse(
                statement_upload_id=statement_upload_id,
                account_id=account_id,
                upload_status=final_status,
                total_rows=result.total_rows,
                imported_rows=imported_rows,
                duplicate_rows=duplicate_rows,
                failed_rows=failed_rows,
            )

        except Exception as exc:
            conn.rollback()

            if active_log_id is not None:
                try:
                    self._processing_log_repo.complete_stage_log(
                        conn,
                        active_log_id,
                        status="failed",
                        total_records=0,
                        successful_records=0,
                        failed_records=0,
                        error_message="Statement import stage failed.",
                    )
                    conn.commit()
                except Exception:
                    conn.rollback()
                    logger.exception(
                        "Failed to update import log for statement %s",
                        statement_upload_id,
                    )

            try:
                self._repo.update_status(
                    conn,
                    statement_upload_id,
                    user_id,
                    StatementUploadStatus.FAILED,
                )
                conn.commit()
            except Exception:
                conn.rollback()
                logger.exception(
                    "Failed to mark statement %s as failed",
                    statement_upload_id,
                )

            if isinstance(exc, AppError):
                raise
            if isinstance(exc, psycopg.Error):
                raise map_psycopg_error(exc) from None

            logger.exception("Statement import failed: %s", statement_upload_id)
            raise BusinessValidationError(
                "Statement import failed. Please retry the import."
            ) from None