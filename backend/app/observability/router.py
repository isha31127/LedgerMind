import hmac
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status

from app.core.authorization import PermissionCode, RoleName, require_permissions, require_roles
from app.core.config import settings
from app.observability.metrics import (
    PROMETHEUS_CONTENT_TYPE,
    get_metrics_summary,
    render_prometheus_metrics,
)
from app.observability.tracing import get_recent_spans

prometheus_router = APIRouter(tags=["Monitoring"])
monitoring_router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


def _authorize_prometheus_scrape(request: Request) -> None:
    """Protect /metrics when METRICS_AUTH_TOKEN or METRICS_REQUIRE_AUTH is enabled."""
    if not settings.enable_metrics_endpoint:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metrics endpoint is disabled.",
        )

    configured_token = (
        settings.metrics_auth_token.get_secret_value()
        if settings.metrics_auth_token is not None
        else None
    )
    requires_auth = bool(configured_token) or settings.metrics_require_auth
    if not requires_auth:
        return

    auth_header = request.headers.get("authorization", "")
    scheme, _, token = auth_header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing metrics scrape credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if configured_token and hmac.compare_digest(token.strip(), configured_token):
        return

    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Invalid metrics scrape credentials.",
    )


@prometheus_router.get(
    "/metrics",
    summary="Prometheus metrics scrape endpoint",
    description="Expose API, database, and AI agent metrics in Prometheus text format.",
)
def prometheus_metrics(request: Request) -> Response:
    """Return Prometheus exposition format metrics for monitoring scrapers."""
    _authorize_prometheus_scrape(request)
    return Response(
        content=render_prometheus_metrics(),
        media_type=PROMETHEUS_CONTENT_TYPE,
    )


@monitoring_router.get(
    "/metrics",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_roles(RoleName.ADMIN)),
        Depends(require_permissions(PermissionCode.LOGS_READ)),
    ],
    summary="Monitoring metrics summary",
    description="Return structured API, database, and AI agent metrics (ADMIN + logs:read only).",
)
def metrics_summary() -> dict[str, Any]:
    """Return structured JSON monitoring metrics for authorized administrators."""
    return get_metrics_summary()


@monitoring_router.get(
    "/traces",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_roles(RoleName.ADMIN)),
        Depends(require_permissions(PermissionCode.LOGS_READ)),
    ],
    summary="Recent distributed trace spans",
    description="Return recent sanitized trace spans (ADMIN + logs:read only).",
)
def recent_traces(
    trace_id: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    """Retrieve recent trace spans optionally filtered by trace_id."""
    spans = get_recent_spans(trace_id=trace_id, limit=limit)
    return {
        "count": len(spans),
        "spans": spans,
    }
