
import json
import logging

import pytest

from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app.core.logging_config import (
    configure_logging,
    request_id_var,
)
from app.middleware.request_id import RequestIDMiddleware


@pytest.fixture
def test_app():

    configure_logging("INFO")

    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)

    @app.get("/test")
    async def test_endpoint(request: Request):

        return {
            "request_id": request.state.request_id
        }

    @app.get("/error")
    async def error_endpoint():

        raise ValueError("Test exception")

    return app


def test_request_id_generated(test_app):

    client = TestClient(test_app)

    response = client.get("/test")

    assert response.status_code == 200

    request_id = response.headers["X-Request-ID"]

    assert request_id
    assert response.json()["request_id"] == request_id


def test_existing_request_id_propagated(test_app):

    client = TestClient(test_app)

    custom_id = "12345678-abcd-1234"

    response = client.get(
        "/test",
        headers={"X-Request-ID": custom_id}
    )

    assert response.headers["X-Request-ID"] == custom_id


def test_invalid_request_id_replaced(test_app):

    client = TestClient(test_app)

    response = client.get(
        "/test",
        headers={"X-Request-ID": "invalid/id"}
    )

    assert response.headers["X-Request-ID"] != "invalid/id"


def test_request_id_available_in_context(test_app):

    client = TestClient(test_app)

    response = client.get("/test")

    assert response.json()["request_id"]
    assert request_id_var.get() == "-"


def test_sensitive_data_redacted():

    from app.core.logging_config import (
        JSONFormatter,
        sanitize
    )

    data = {
        "username": "isha",
        "password": "secret123",
        "access_token": "abc123",
        "account_number": "1234567890"
    }

    result = sanitize(data)

    assert result["username"] == "isha"
    assert result["password"] == "[REDACTED]"
    assert result["access_token"] == "[REDACTED]"
    assert result["account_number"] == "[REDACTED]"


def test_json_log_format():

    from app.core.logging_config import JSONFormatter

    record = logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname="test.py",
        lineno=10,
        msg="Testing structured logging",
        args=(),
        exc_info=None
    )

    record.request_id = "test-request-id"
    record.component = "testing"

    output = JSONFormatter().format(record)

    parsed = json.loads(output)

    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "app.test"
    assert parsed["message"] == "Testing structured logging"
    assert parsed["request_id"] == "test-request-id"
    assert parsed["component"] == "testing"
