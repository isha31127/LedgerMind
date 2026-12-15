import logging
import re
import time
from typing import Any
import uuid

from app.core.logging_config import request_id_var
from app.observability.metrics import (
    http_requests_in_progress,
    record_application_exception,
    record_http_request,
)
from app.observability.tracing import start_span

logger = logging.getLogger("app.http")

REQUEST_ID_PATTERN = re.compile(r"^[a-fA-F0-9-]{1,64}$")
UNMATCHED_ROUTE_LABEL = "<unmatched>"


def _resolve_route_label(scope: dict[str, Any]) -> str:
    route = scope.get("route")
    if route is not None:
        template = getattr(route, "path_format", None) or getattr(route, "path", None)
        if template:
            return str(template)
    return UNMATCHED_ROUTE_LABEL


class ObservabilityMiddleware:
    """Unified ASGI middleware for request correlation, W3C tracing, and metrics."""

    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        incoming_id = headers.get(b"x-request-id", b"").decode("ascii", errors="ignore")

        if incoming_id and REQUEST_ID_PATTERN.fullmatch(incoming_id):
            request_id = incoming_id
        else:
            request_id = str(uuid.uuid4())

        req_token = request_id_var.set(request_id)
        scope.setdefault("state", {})["request_id"] = request_id

        method = str(scope.get("method", "UNKNOWN")).upper()
        raw_path = str(scope.get("path", "/"))
        start_time = time.perf_counter()
        status_code = 500
        traceparent_header: str | None = None

        http_requests_in_progress.inc()
        try:
            with start_span(
                f"HTTP {method}",
                kind="SERVER",
                component="http",
                attributes={"http.method": method, "http.target": raw_path},
                incoming_headers=headers,
            ) as span_ctx:
                if span_ctx is not None:
                    scope["state"]["trace_id"] = span_ctx["trace_id"]
                    scope["state"]["span_id"] = span_ctx["span_id"]
                    traceparent_header = span_ctx["traceparent"]

                async def send_with_correlation(message: dict[str, Any]) -> None:
                    nonlocal status_code
                    if message["type"] == "http.response.start":
                        status_code = int(message["status"])
                        response_headers = [
                            (key, value)
                            for key, value in message.get("headers", [])
                            if key.lower() not in (b"x-request-id", b"traceparent")
                        ]
                        response_headers.append(
                            (b"x-request-id", request_id.encode("ascii"))
                        )
                        if traceparent_header:
                            response_headers.append(
                                (b"traceparent", traceparent_header.encode("ascii"))
                            )
                        message["headers"] = response_headers
                    await send(message)

                try:
                    await self.app(scope, receive, send_with_correlation)
                except BaseException as exc:
                    record_application_exception(type(exc).__name__)
                    raise
        finally:
            http_requests_in_progress.dec()
            duration_seconds = max(0.0, time.perf_counter() - start_time)
            duration_ms = round(duration_seconds * 1000, 2)
            route_label = _resolve_route_label(scope)

            record_http_request(
                method=method,
                path=route_label,
                status_code=status_code,
                duration_seconds=duration_seconds,
            )

            logger.info(
                "HTTP request completed",
                extra={
                    "component": "http",
                    "method": method,
                    "path": raw_path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_var.reset(req_token)


__all__ = [
    "ObservabilityMiddleware",
    "REQUEST_ID_PATTERN",
    "UNMATCHED_ROUTE_LABEL",
]
