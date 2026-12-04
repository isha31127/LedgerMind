from datetime import UTC, datetime, timedelta
import logging
import os
from typing import Any
from unittest.mock import patch
from uuid import uuid4

import jwt
import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from app.core.config import Settings, settings
from app.core.security import (
    create_access_token,
    hash_password,
    verify_password,
)
from app.db.connection import get_db_connection
from app.main import app


class FakeAuthCursor:
    """In-memory mock for a Psycopg cursor."""

    def __init__(self, conn: "FakeAuthConnection") -> None:
        self._conn = conn

    def __enter__(self) -> "FakeAuthCursor":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    def execute(self, query: Any, params: tuple[Any, ...] = ()) -> None:
        self._conn.executed.append((query, tuple(params)))
        if self._conn.side_effects:
            effect = self._conn.side_effects.pop(0)
            if isinstance(effect, Exception):
                raise effect
            self._conn._current_row = effect
        else:
            self._conn._current_row = None

    def fetchone(self) -> dict[str, Any] | None:
        return self._conn._current_row


class FakeAuthConnection:
    """In-memory mock for a Psycopg Connection."""

    def __init__(self, side_effects: list[Any] | None = None) -> None:
        self.side_effects: list[Any] = list(side_effects or [])
        self.executed: list[tuple[Any, tuple[Any, ...]]] = []
        self.committed = 0
        self.rolled_back = 0
        self._current_row: dict[str, Any] | None = None

    def cursor(self, row_factory: Any = None) -> FakeAuthCursor:
        return FakeAuthCursor(self)

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:
        self.rolled_back += 1


def _client_with_conn(conn: FakeAuthConnection) -> TestClient:
    def _override_db():
        yield conn

    app.dependency_overrides[get_db_connection] = _override_db
    return TestClient(app)


def test_password_hashing_and_verification() -> None:
    raw = "StrongPass#2026"
    digest = hash_password(raw)

    assert digest != raw
    assert digest.startswith("$argon2id$")
    assert verify_password(raw, digest) is True
    assert verify_password("WrongPass#2026", digest) is False
    assert verify_password(raw, "not-a-valid-hash") is False


def test_jwt_token_generation_and_expiration() -> None:
    user_id = uuid4()
    token = create_access_token(user_id)
    decoded = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[settings.jwt_algorithm],
    )
    assert decoded["sub"] == str(user_id)
    assert decoded["exp"] - decoded["iat"] == settings.access_token_expire_minutes * 60

    expired_token = create_access_token(
        user_id,
        expires_delta=timedelta(seconds=-10),
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        jwt.decode(
            expired_token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
        )


def test_missing_jwt_secret_key_raises_config_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql://u:p@localhost/db")

    monkeypatch.setenv("JWT_SECRET_KEY", "   ")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url="postgresql://u:p@localhost/db")


def test_auth_endpoints_registered_in_openapi() -> None:
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        TestClient(app) as client,
    ):
        response = client.get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/auth/register" in paths
    assert "post" in paths["/api/v1/auth/register"]
    assert "/api/v1/auth/login" in paths
    assert "post" in paths["/api/v1/auth/login"]


def test_register_user_success_stores_hash_and_hides_sensitive_fields() -> None:
    user_id = uuid4()
    now = datetime.now(UTC)
    created_row = {
        "id": user_id,
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "created_at": now,
    }
    conn = FakeAuthConnection(side_effects=[None, created_row])

    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            response = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "  Suhani Sagar  ",
                    "email": "  Suhani@Example.com ",
                    "password": "MySecretPassword123",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 201
    body = response.json()
    assert body["id"] == str(user_id)
    assert body["full_name"] == "Suhani Sagar"
    assert body["email"] == "suhani@example.com"
    assert "password" not in body
    assert "password_hash" not in body
    assert conn.committed == 1
    assert conn.rolled_back == 0

    insert_params = conn.executed[1][1]
    stored_hash = insert_params[3]
    assert stored_hash != "MySecretPassword123"
    assert stored_hash.startswith("$argon2id$")
    assert verify_password("MySecretPassword123", stored_hash) is True


def test_register_duplicate_email_returns_409() -> None:
    conn = FakeAuthConnection(side_effects=[{"id": uuid4()}])
    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            response = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Suhani",
                    "email": "suhani@example.com",
                    "password": "MySecretPassword123",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 409
    assert conn.committed == 0
    assert conn.rolled_back == 1

    conn_race = FakeAuthConnection(
        side_effects=[None, psycopg.errors.UniqueViolation("users_email_key")]
    )
    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn_race) as client,
        ):
            race_resp = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Suhani",
                    "email": "suhani@example.com",
                    "password": "MySecretPassword123",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert race_resp.status_code == 409
    assert conn_race.rolled_back == 1


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"full_name": "", "email": "a@b.com", "password": "Password123"},
        {"full_name": "   ", "email": "a@b.com", "password": "Password123"},
        {"full_name": "A" * 101, "email": "a@b.com", "password": "Password123"},
        {"full_name": "User", "email": "not-an-email", "password": "Password123"},
        {"full_name": "User", "email": "a@b.com", "password": "short"},
        {"full_name": "User", "email": "a@b.com", "password": "        "},
    ],
)
def test_register_invalid_data_returns_422(bad_payload: dict[str, str]) -> None:
    conn = FakeAuthConnection()
    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            response = client.post("/api/v1/auth/register", json=bad_payload)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 422


def test_login_success_returns_jwt_and_safe_user_payload() -> None:
    user_id = uuid4()
    now = datetime.now(UTC)
    stored_hash = hash_password("MySecretPassword123")
    user_row = {
        "id": user_id,
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "password_hash": stored_hash,
        "created_at": now,
    }
    conn = FakeAuthConnection(side_effects=[user_row])

    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            response = client.post(
                "/api/v1/auth/login",
                json={
                    "email": "Suhani@Example.com",
                    "password": "MySecretPassword123",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.access_token_expire_minutes * 60
    assert body["user"]["id"] == str(user_id)
    assert body["user"]["email"] == "suhani@example.com"
    assert "password" not in body["user"]
    assert "password_hash" not in body["user"]
    assert "password_hash" not in response.text
    assert settings.jwt_secret_key.get_secret_value() not in response.text

    claims = jwt.decode(
        body["access_token"],
        settings.jwt_secret_key.get_secret_value(),
        algorithms=[settings.jwt_algorithm],
    )
    assert claims["sub"] == str(user_id)


def test_login_invalid_password_and_unknown_email_return_identical_401() -> None:
    wrong_pw_row = {
        "id": uuid4(),
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "password_hash": hash_password("CorrectPassword123"),
        "created_at": datetime.now(UTC),
    }
    conn_wrong_pw = FakeAuthConnection(side_effects=[wrong_pw_row])
    conn_unknown = FakeAuthConnection(side_effects=[None])

    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn_wrong_pw) as client,
        ):
            resp_wrong_pw = client.post(
                "/api/v1/auth/login",
                json={"email": "suhani@example.com", "password": "WrongPassword"},
            )
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn_unknown) as client,
        ):
            resp_unknown = client.post(
                "/api/v1/auth/login",
                json={"email": "nobody@example.com", "password": "WrongPassword"},
            )
    finally:
        app.dependency_overrides.clear()

    assert resp_wrong_pw.status_code == 401
    assert resp_unknown.status_code == 401
    assert resp_wrong_pw.json() == resp_unknown.json()
    assert resp_wrong_pw.json() == {"detail": "Invalid email or password."}


def test_database_error_returns_sanitized_500_without_leaking_secrets(
    caplog: pytest.LogCaptureFixture,
) -> None:
    conn = FakeAuthConnection(
        side_effects=[psycopg.OperationalError("secret host 10.0.0.8 failed")]
    )
    caplog.set_level(logging.ERROR)

    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            response = client.post(
                "/api/v1/auth/login",
                json={
                    "email": "suhani@example.com",
                    "password": "SuperSecretPlainPassword",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 500
    assert "10.0.0.8" not in response.text
    assert "SuperSecretPlainPassword" not in response.text
    assert "SuperSecretPlainPassword" not in caplog.text
    assert settings.jwt_secret_key.get_secret_value() not in caplog.text
