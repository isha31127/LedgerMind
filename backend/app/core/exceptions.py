from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.observability.metrics import record_application_exception


class AppError(Exception):
    """Base application exception carrying a safe HTTP status code and detail."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail: str = "An unexpected internal error occurred."

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.default_detail
        super().__init__(self.detail)


class BusinessValidationError(AppError):
    """Raised when a request violates a domain or query validation rule (400)."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Invalid request parameters."


class ForbiddenOperationError(AppError):
    """Raised when an authenticated caller is forbidden from modifying a resource (403)."""

    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "You do not have permission to perform this action."


class ResourceNotFoundError(AppError):
    """Raised when a resource does not exist or is not owned by the caller (404)."""

    status_code = status.HTTP_404_NOT_FOUND
    default_detail = "Resource not found."


class ConflictError(AppError):
    """Raised when an operation conflicts with existing data or references (409)."""

    status_code = status.HTTP_409_CONFLICT
    default_detail = "Operation conflicts with existing records."


class PayloadTooLargeError(AppError):
    """Raised when an uploaded payload exceeds the configured maximum size (413)."""

    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    default_detail = "Uploaded file exceeds the maximum allowed size."


class UnsupportedMediaTypeError(AppError):
    """Raised when an uploaded file format or MIME type is not supported (415)."""

    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    default_detail = "Unsupported file type."


class DatabaseOperationError(AppError):
    """Raised when a database failure occurs, hiding internal SQL details (500)."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "An unexpected internal error occurred."


class StorageOperationError(AppError):
    """Raised when saving or cleaning up a file fails, hiding server paths (500)."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = "Failed to store the uploaded statement file."


async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    """Serialize AppError exceptions using FastAPI's standard detail envelope."""
    record_application_exception(type(exc).__name__)
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register shared application exception handlers on the FastAPI instance."""
    app.add_exception_handler(AppError, app_error_handler)
