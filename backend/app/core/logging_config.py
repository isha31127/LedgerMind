
import json
import logging
import re
import sys
import traceback

from datetime import datetime, timezone
from contextvars import ContextVar


# Current request and trace context, shared across application components.
request_id_var: ContextVar[str] = ContextVar(
    "request_id",
    default="-"
)
trace_id_var: ContextVar[str] = ContextVar(
    "trace_id",
    default="-"
)
span_id_var: ContextVar[str] = ContextVar(
    "span_id",
    default="-"
)


# Fields that must never be logged.
SENSITIVE_FIELDS = {
    "password",
    "passwd",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "secret",
    "secret_key",
    "api_key",
    "account_number",
    "card_number",
    "cvv",
    "pin",
    "bank_balance",
    "transaction_amount",
    "financial_data",
}

# Redact sensitive key-value pairs in text messages.
SENSITIVE_PATTERN = re.compile(
    r"""(?i)\b(password|passwd|access_token|refresh_token|
    authorization|token|secret|api_key|account_number|
    card_number|cvv|pin|bank_balance|transaction_amount|
    financial_data)\b(\s*[:=]\s*)("[^"]*"|'[^']*'|[^\s,;]+)""",
    re.VERBOSE,
)


def redact_message(message: str) -> str:
    """Remove sensitive key-value pairs from log messages."""

    return SENSITIVE_PATTERN.sub(
        lambda match: f"{match.group(1)}={ '[REDACTED]' }",
        message
    )


def sanitize(value):
    """Recursively remove sensitive values from structured data."""

    if isinstance(value, dict):
        return {
            key: (
                "[REDACTED]"
                if key.lower() in SENSITIVE_FIELDS
                else sanitize(item)
            )
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [sanitize(item) for item in value]

    if isinstance(value, str):
        return redact_message(value)

    return value


class RequestContextFilter(logging.Filter):
    """Attach request and trace context to every log record."""

    def filter(self, record):
        record.request_id = request_id_var.get()
        record.trace_id = trace_id_var.get()
        record.span_id = span_id_var.get()
        record.component = getattr(
            record,
            "component",
            record.name.split(".")[0]
        )
        return True


class JSONFormatter(logging.Formatter):
    """Convert logging records into structured JSON."""

    def format(self, record):

        log_data = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=timezone.utc
            ).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_message(record.getMessage()),
            "request_id": getattr(
                record,
                "request_id",
                "-"
            ),
            "component": getattr(
                record,
                "component",
                "application"
            ),
        }

        trace_id = getattr(record, "trace_id", "-")
        if trace_id and trace_id != "-":
            log_data["trace_id"] = trace_id

        span_id = getattr(record, "span_id", "-")
        if span_id and span_id != "-":
            log_data["span_id"] = span_id

        if record.exc_info:
            exc_type, exc_value, exc_tb = record.exc_info

            log_data["exception"] = {
                "type": exc_type.__name__,
                "message": redact_message(str(exc_value)),
                "traceback": redact_message(
                    "".join(
                        traceback.format_exception(
                            exc_type,
                            exc_value,
                            exc_tb
                        )
                    )
                ),
            }
        allowed_fields = {
            "method",
            "path",
            "status_code",
            "duration_ms",
        }

        for field in allowed_fields:
            if hasattr(record, field):
                log_data[field] = getattr(record, field)

        return json.dumps(
            sanitize(log_data),
            default=str
        )


def configure_logging(
    level: str = "INFO"
):
    """Configure centralized application logging."""

    root_logger = logging.getLogger()

    root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)

    handler.setFormatter(JSONFormatter())
    handler.addFilter(RequestContextFilter())

    root_logger.addHandler(handler)

    root_logger.setLevel(
        getattr(logging, level.upper(), logging.INFO)
    )

    # Avoid duplicate records from common third-party loggers.
    logging.getLogger("uvicorn.access").handlers.clear()
    logging.getLogger("uvicorn.access").propagate = True
