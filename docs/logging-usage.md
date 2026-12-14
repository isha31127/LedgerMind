
# LedgerMind Logging Usage Guide

## 1. Overview

LedgerMind uses centralized structured logging through
Python's standard logging module.

All application logs are generated in JSON format.

The logging implementation provides:

- Timestamp
- Log level
- Logger name
- Message
- Request ID
- Component
- Exception details

## 2. Getting a Logger

Every module should create its own logger.

```python
import logging

logger = logging.getLogger(__name__)
```

Do not configure logging separately inside individual modules.

## 3. Logging Levels

| Level | Usage |
|---|---|
| DEBUG | Detailed debugging information |
| INFO | Normal application activity |
| WARNING | Unexpected but recoverable situations |
| ERROR | Application operation failures |
| CRITICAL | Severe application failures |

Example:

```python
logger.info("Account retrieved successfully")
logger.warning("Account not found")
logger.error("Database operation failed")
```

## 4. Structured Logging

Use extra to attach component information.

```python
logger.info(
    "Transaction created",
    extra={
        "component": "transactions"
    }
)
```

Do not place sensitive financial information
inside log messages or extra fields.

## 5. Request Tracking

Every HTTP request receives an X-Request-ID.

The ID can be accessed using:

```python
from app.core.observability import get_request_id

request_id = get_request_id()
```

Pass the same ID when communicating with
other internal services that support correlation.

## 6. Exception Logging

Use logger.exception() inside exception handling
when the exception is being handled locally.

```python
try:
    perform_operation()

except Exception:
    logger.exception("Operation failed")
    raise
```

Unexpected HTTP exceptions are handled centrally.

Avoid logging the same exception multiple times.

## 7. Sensitive Data

Never log:

- Passwords
- Access tokens
- Refresh tokens
- API keys
- Authorization headers
- Bank account numbers
- Card details
- PINs or CVVs
- Transaction amounts
- Private financial information

Log generic operation descriptions instead.

## 8. Logging Separation

Application logging:
Technical execution, errors and request tracking.

Audit logging:
Business and security events stored through
the audit logging implementation.

Agent execution logging:
Advisor and agent workflow execution records.

These systems must remain separate.

## 9. Running Tests

```bash
pytest tests/test_observability.py -v
```
