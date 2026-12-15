
import logging

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.observability import get_request_id, get_trace_id
from app.observability.metrics import record_application_exception


logger = logging.getLogger(__name__)


async def global_exception_handler(
    request: Request,
    exc: Exception
):
    record_application_exception(type(exc).__name__)
    logger.error(
        "Unhandled application exception",
        exc_info=(
            type(exc),
            exc,
            exc.__traceback__
        ),
        extra={
            "component": "exception_handler"
        }
    )

    content = {
        "success": False,
        "message": "Internal server error",
        "request_id": get_request_id(),
    }
    trace_id = get_trace_id()
    if trace_id:
        content["trace_id"] = trace_id

    return JSONResponse(
        status_code=500,
        content=content,
    )
