
import logging

from fastapi import Request
from fastapi.responses import JSONResponse

from app.core.observability import get_request_id


logger = logging.getLogger(__name__)


async def global_exception_handler(
    request: Request,
    exc: Exception
):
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

    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "message": "Internal server error",
            "request_id": get_request_id()
        }
    )
