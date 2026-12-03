from unittest.mock import patch

from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient

from app.api.v1.router import api_router
from app.main import APP_DESCRIPTION, APP_TITLE, APP_VERSION, app


def test_app_initialization() -> None:
    """Verify the FastAPI application and central API router are initialized."""
    assert isinstance(app, FastAPI)
    assert isinstance(api_router, APIRouter)
    assert app.router.lifespan_context is not None


def test_app_metadata() -> None:
    """Verify application title, description, and version metadata."""
    assert app.title == "LedgerMind API"
    assert app.title == APP_TITLE
    assert app.version == "1.0.0"
    assert app.version == APP_VERSION
    assert app.description == APP_DESCRIPTION
    assert len(app.description.strip()) > 0


def test_lifespan_initializes_and_closes_database_pool() -> None:
    """Verify application lifespan opens and closes the shared DB pool."""
    with (
        patch("app.main.open_pool") as mock_open_pool,
        patch("app.main.close_pool") as mock_close_pool,
    ):
        with TestClient(app) as client:
            mock_open_pool.assert_called_once_with()
            mock_close_pool.assert_not_called()
            response = client.get("/health")
            assert response.status_code == 200

        mock_close_pool.assert_called_once_with()


def test_health_endpoint_independent_of_database() -> None:
    """Verify GET /health returns HTTP 200 even when the database is unavailable."""
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        patch(
            "app.main.check_database_connection",
            side_effect=RuntimeError("database offline"),
        ),
        TestClient(app) as client,
    ):
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "healthy",
        "application": "LedgerMind API",
    }


def test_readiness_endpoint_returns_200_when_database_available() -> None:
    """Verify GET /health/ready returns HTTP 200 when DB connectivity succeeds."""
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        patch("app.main.check_database_connection") as mock_check,
        TestClient(app) as client,
    ):
        response = client.get("/health/ready")

    mock_check.assert_called_once_with()
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "application": "LedgerMind API",
        "database": "available",
    }


def test_readiness_endpoint_returns_503_safely_when_database_unavailable() -> None:
    """Verify GET /health/ready returns HTTP 503 without leaking internal details."""
    secret_error = RuntimeError("password authentication failed for host 10.0.0.5")
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        patch("app.main.check_database_connection", side_effect=secret_error),
        TestClient(app) as client,
    ):
        response = client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "unavailable",
        "application": "LedgerMind API",
        "database": "unavailable",
    }
    assert "10.0.0.5" not in response.text
    assert "password" not in response.text


def test_openapi_json_and_swagger_metadata() -> None:
    """Verify /openapi.json is generated with expected metadata and Health tag."""
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        TestClient(app) as client,
    ):
        response = client.get("/openapi.json")

    assert response.status_code == 200
    schema = response.json()

    assert schema["info"]["title"] == "LedgerMind API"
    assert schema["info"]["version"] == "1.0.0"
    assert schema["info"]["description"] == APP_DESCRIPTION
    assert "/health" in schema["paths"]
    assert "/health/ready" in schema["paths"]
    assert "Health" in schema["paths"]["/health"]["get"]["tags"]
    assert "Health" in schema["paths"]["/health/ready"]["get"]["tags"]
    assert [
        path for path in schema["paths"] if path.startswith("/api/v1")
    ] == []


def test_swagger_docs_accessible() -> None:
    """Verify /docs Swagger UI endpoint is accessible."""
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        TestClient(app) as client,
    ):
        response = client.get("/docs")

    assert response.status_code == 200
    assert "swagger-ui" in response.text.lower()
    assert "LedgerMind API" in response.text
