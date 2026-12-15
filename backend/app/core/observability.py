from app.core.logging_config import request_id_var, span_id_var, trace_id_var


def get_request_id() -> str:
    """
    Retrieve the current request correlation ID.

    Can be used by routers, services and repositories.
    """
    return request_id_var.get()


def get_trace_id() -> str | None:
    """Retrieve the active W3C distributed trace ID, or None if no trace is active."""
    value = trace_id_var.get()
    return None if not value or value == "-" else value


def get_span_id() -> str | None:
    """Retrieve the active W3C span ID, or None if no span is active."""
    value = span_id_var.get()
    return None if not value or value == "-" else value


__all__ = [
    "get_request_id",
    "get_span_id",
    "get_trace_id",
]
