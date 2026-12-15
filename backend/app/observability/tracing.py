from collections import deque
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
import re
import secrets
import threading
import time
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator

from app.core.logging_config import (
    request_id_var,
    sanitize,
    span_id_var,
    trace_id_var,
)

_TRACEPARENT_PATTERN = re.compile(
    r"^([0-9a-f]{2})-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$"
)
_HEX_32_ZERO = "0" * 32
_HEX_16_ZERO = "0" * 16
_TRACER = trace.get_tracer("ledgermind")
_PROPAGATOR = TraceContextTextMapPropagator()

_SPAN_KIND_MAP: dict[str, SpanKind] = {
    "INTERNAL": SpanKind.INTERNAL,
    "SERVER": SpanKind.SERVER,
    "CLIENT": SpanKind.CLIENT,
    "PRODUCER": SpanKind.PRODUCER,
    "CONSUMER": SpanKind.CONSUMER,
}

_SENSITIVE_TRACE_ATTR_KEYS = frozenset(
    {
        "password",
        "password_hash",
        "passwd",
        "token",
        "access_token",
        "refresh_token",
        "authorization",
        "jwt",
        "jwt_secret",
        "jwt_secret_key",
        "secret",
        "secret_key",
        "api_key",
        "account_number",
        "card_number",
        "cvv",
        "pin",
        "balance",
        "bank_balance",
        "amount",
        "transaction_amount",
        "financial_data",
    }
)


def _sanitize_attributes(attributes: dict[str, Any] | None) -> dict[str, Any]:
    if not attributes:
        return {}
    cleaned: dict[str, Any] = {}
    for key, value in attributes.items():
        if str(key).lower() in _SENSITIVE_TRACE_ATTR_KEYS:
            cleaned[key] = "[REDACTED]"
        else:
            cleaned[key] = sanitize(value)
    return cleaned


def is_valid_trace_id(value: str | None) -> bool:
    """Validate a 32-char lowercase hex W3C trace ID."""
    return bool(
        value
        and len(value) == 32
        and value != _HEX_32_ZERO
        and all(ch in "0123456789abcdef" for ch in value)
    )


def is_valid_span_id(value: str | None) -> bool:
    """Validate a 16-char lowercase hex W3C span ID."""
    return bool(
        value
        and len(value) == 16
        and value != _HEX_16_ZERO
        and all(ch in "0123456789abcdef" for ch in value)
    )


def generate_trace_id() -> str:
    """Generate a non-zero 128-bit W3C trace ID."""
    return secrets.token_hex(16)


def generate_span_id() -> str:
    """Generate a non-zero 64-bit W3C span ID."""
    return secrets.token_hex(8)


def parse_traceparent(header_value: str | None) -> tuple[str, str, str] | None:
    """Parse and validate a W3C traceparent header (`00-<trace_id>-<span_id>-<flags>`).

    Rejects version `ff`, non-lowercase hex, all-zero trace/span IDs, and malformed values.
    """
    if not header_value:
        return None
    normalized = header_value.strip()
    match = _TRACEPARENT_PATTERN.fullmatch(normalized)
    if match is None:
        return None
    version, trace_id, parent_span_id, flags = match.groups()
    if version == "ff":
        return None
    if not is_valid_trace_id(trace_id) or not is_valid_span_id(parent_span_id):
        return None
    return trace_id, parent_span_id, flags


def format_traceparent(trace_id: str, span_id: str, flags: str = "01") -> str:
    """Format a W3C `traceparent` header string."""
    safe_flags = flags if len(flags) == 2 and all(c in "0123456789abcdef" for c in flags) else "01"
    return f"00-{trace_id}-{span_id}-{safe_flags}"


def _extract_header(headers: Mapping[Any, Any], target_name: str) -> str | None:
    target_lower = target_name.lower()
    for raw_key, raw_val in headers.items():
        key = raw_key.decode("latin-1") if isinstance(raw_key, bytes) else str(raw_key)
        if key.lower() == target_lower:
            if isinstance(raw_val, bytes):
                return raw_val.decode("ascii", errors="ignore")
            return str(raw_val)
    return None


@dataclass(frozen=True)
class RecordedSpan:
    """Safe, structured representation of a completed distributed trace span."""

    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    kind: str
    component: str
    request_id: str | None
    status: str
    started_at: datetime
    ended_at: datetime
    duration_ms: float
    error_type: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize span fields for monitoring and debugging responses."""
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "kind": self.kind,
            "component": self.component,
            "request_id": self.request_id,
            "status": self.status,
            "started_at": self.started_at.isoformat(),
            "ended_at": self.ended_at.isoformat(),
            "duration_ms": self.duration_ms,
            "error_type": self.error_type,
            "attributes": dict(self.attributes),
        }


class SpanRecorder:
    """Thread-safe bounded in-memory buffer of recent distributed trace spans."""

    def __init__(self, maxlen: int = 500) -> None:
        self._lock = threading.Lock()
        self._spans: deque[RecordedSpan] = deque(maxlen=maxlen)

    def record(self, span: RecordedSpan) -> None:
        with self._lock:
            self._spans.append(span)

    def list_recent(
        self,
        *,
        trace_id: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._spans)
        if trace_id:
            items = [item for item in items if item.trace_id == trace_id]
        if limit > 0:
            items = items[-limit:]
        return [item.to_dict() for item in reversed(items)]

    def clear(self) -> None:
        with self._lock:
            self._spans.clear()


span_recorder = SpanRecorder()


def get_recent_spans(
    *,
    trace_id: str | None = None,
    limit: int = 50,
) -> list[dict[str, Any]]:
    """Return recent recorded distributed trace spans, newest first."""
    return span_recorder.list_recent(trace_id=trace_id, limit=limit)


def clear_recorded_spans() -> None:
    """Clear the in-memory span recorder buffer (intended for tests)."""
    span_recorder.clear()


@contextmanager
def start_span(
    name: str,
    *,
    kind: str = "INTERNAL",
    component: str = "application",
    attributes: dict[str, Any] | None = None,
    incoming_headers: Mapping[Any, Any] | None = None,
    only_if_active: bool = False,
) -> Iterator[dict[str, str] | None]:
    """Execute a block inside a distributed trace span linked to the active trace context.

    Supports W3C `traceparent` extraction on incoming requests, OpenTelemetry spans when an
    SDK TracerProvider is configured, and native ContextVar correlation when running without
    an external collector.
    """
    current_trace = trace_id_var.get()
    current_span = span_id_var.get()
    has_active_trace = is_valid_trace_id(current_trace)

    parsed_incoming: tuple[str, str, str] | None = None
    if not has_active_trace and incoming_headers is not None:
        parsed_incoming = parse_traceparent(_extract_header(incoming_headers, "traceparent"))

    if only_if_active and not has_active_trace and parsed_incoming is None:
        yield None
        return

    carrier_ctx = None
    if parsed_incoming is not None and incoming_headers is not None:
        carrier = {
            "traceparent": format_traceparent(*parsed_incoming),
        }
        tracestate = _extract_header(incoming_headers, "tracestate")
        if tracestate:
            carrier["tracestate"] = tracestate
        carrier_ctx = _PROPAGATOR.extract(carrier=carrier)

    safe_attrs = _sanitize_attributes(attributes)
    otel_kind = _SPAN_KIND_MAP.get(kind.upper(), SpanKind.INTERNAL)

    if parsed_incoming is not None:
        active_trace_id = parsed_incoming[0]
        parent_span_id: str | None = parsed_incoming[1]
    elif has_active_trace:
        active_trace_id = current_trace
        parent_span_id = current_span if is_valid_span_id(current_span) else None
    else:
        active_trace_id = generate_trace_id()
        parent_span_id = None

    started_at = datetime.now(UTC)
    started_perf = time.perf_counter()
    status_label = "OK"
    error_type: str | None = None

    with _TRACER.start_as_current_span(
        name,
        context=carrier_ctx,
        kind=otel_kind,
    ) as otel_span:
        otel_ctx = otel_span.get_span_context()
        if otel_span.is_recording() and otel_ctx is not None and otel_ctx.is_valid:
            active_trace_id = format(otel_ctx.trace_id, "032x")
            active_span_id = format(otel_ctx.span_id, "016x")
            for attr_key, attr_val in safe_attrs.items():
                if isinstance(attr_val, (str, bool, int, float)):
                    otel_span.set_attribute(attr_key, attr_val)
        else:
            active_span_id = generate_span_id()

        trace_token = trace_id_var.set(active_trace_id)
        span_token = span_id_var.set(active_span_id)

        try:
            yield {
                "trace_id": active_trace_id,
                "span_id": active_span_id,
                "parent_span_id": parent_span_id or "",
                "traceparent": format_traceparent(active_trace_id, active_span_id),
            }
        except BaseException as exc:
            status_label = "ERROR"
            error_type = type(exc).__name__
            if otel_span.is_recording():
                otel_span.set_status(Status(StatusCode.ERROR, error_type))
                otel_span.record_exception(exc)
            raise
        finally:
            duration_ms = round((time.perf_counter() - started_perf) * 1000, 3)
            ended_at = datetime.now(UTC)
            req_id = request_id_var.get()
            span_recorder.record(
                RecordedSpan(
                    trace_id=active_trace_id,
                    span_id=active_span_id,
                    parent_span_id=parent_span_id,
                    name=name,
                    kind=kind.upper(),
                    component=component,
                    request_id=None if req_id == "-" else req_id,
                    status=status_label,
                    started_at=started_at,
                    ended_at=ended_at,
                    duration_ms=duration_ms,
                    error_type=error_type,
                    attributes=safe_attrs,
                )
            )
            span_id_var.reset(span_token)
            trace_id_var.reset(trace_token)


__all__ = [
    "RecordedSpan",
    "SpanRecorder",
    "clear_recorded_spans",
    "format_traceparent",
    "generate_span_id",
    "generate_trace_id",
    "get_recent_spans",
    "is_valid_span_id",
    "is_valid_trace_id",
    "parse_traceparent",
    "span_recorder",
    "start_span",
]
