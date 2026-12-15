from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.exceptions import register_exception_handlers
from app.db.connection import check_database_connection, close_pool, open_pool

from app.core.logging_config import configure_logging
from app.core.exception_handlers import global_exception_handler
from app.observability.middleware import ObservabilityMiddleware
from app.observability.router import prometheus_router


logger = logging.getLogger(__name__)

APP_TITLE = (
    settings.app_name
    if settings.app_name.endswith("API")
    else f"{settings.app_name} API"
)
APP_DESCRIPTION = (
    "AI-powered financial intelligence and personal finance management platform API."
)
APP_VERSION = "1.0.0"


class HealthResponse(BaseModel):
    """Response schema for the liveness health check endpoint."""

    status: str
    application: str


class ReadinessResponse(BaseModel):
    """Response schema for the database readiness health check endpoint."""

    status: str
    application: str
    database: str


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup and shutdown lifecycle events."""
    logger.info("Starting %s", APP_TITLE)
    open_pool()
    try:
        yield
    finally:
        close_pool()
        logger.info("Shutting down %s", APP_TITLE)


app = FastAPI(
    title=APP_TITLE,
    description=APP_DESCRIPTION,
    version=APP_VERSION,
    lifespan=lifespan,
)

# Register shared application exception handlers, observability middleware, and routers
app.add_middleware(ObservabilityMiddleware)
register_exception_handlers(app)
app.add_exception_handler(Exception, global_exception_handler)
app.include_router(prometheus_router)
app.include_router(api_router, prefix="/api/v1")


@app.get(
    "/health",
    tags=["Health"],
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Liveness health check",
    description="Verify that the LedgerMind API application is running.",
)
async def health_check() -> HealthResponse:
    """Return application liveness status without external service dependencies."""
    return HealthResponse(
        status="healthy",
        application=APP_TITLE,
    )


@app.get(
    "/health/ready",
    tags=["Health"],
    response_model=ReadinessResponse,
    responses={
        status.HTTP_200_OK: {
            "model": ReadinessResponse,
            "description": "Application and PostgreSQL database are ready.",
        },
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ReadinessResponse,
            "description": "Database is unavailable.",
        },
    },
    summary="Readiness health check",
    description="Verify that the application can connect to PostgreSQL.",
)
def readiness_check() -> ReadinessResponse | JSONResponse:
    """Check PostgreSQL connectivity via the shared connection pool."""
    try:
        check_database_connection()
    except Exception as exc:
        logger.warning(
            "Database readiness check failed (%s).",
            type(exc).__name__,
        )
        payload = ReadinessResponse(
            status="unavailable",
            application=APP_TITLE,
            database="unavailable",
        )
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    return ReadinessResponse(
        status="ready",
        application=APP_TITLE,
        database="available",
    )
