from datetime import UTC, datetime, timedelta
import logging
import os
from typing import Annotated, Any
from uuid import UUID, uuid4

import jwt
import psycopg
import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from app.core.config import settings
from app.core.dependencies import get_current_user
from app.core.security import (
    TokenValidationError,
    create_access_token,
    decode_access_token,
)
from app.db.connection import get_db_connection
from app.modules.auth.router import router as auth_router
from app.modules.auth.schema import UserResponse
from tests.auth.test_auth import FakeAuthConnection


def _build_protected_test_app(conn: FakeAuthConnection) -> FastAPI:
    test_app = FastAPI()
    router = APIRouter()

    @router.get("/protected")
    def protected_route(
        current_user: Annotated[UserResponse, Depends(get_current_user)],
    ) -> dict[str, Any]:
        return {
            "user_id": str(current_user.id),
            "email": current_user.email,
            "full_name": current_user.full_name,
        }

    test_app.include_router(router)

    def _override_db():
        yield conn

    test_app.dependency_overrides[get_db_connection] = _override_db
    return test_app


def test_decode_access_token_valid_and_invalid_cases() -> None:
    user_id = uuid4()
    valid_token = create_access_token(user_id)
    assert decode_access_token(valid_token) == user_id

    for bad in ("", "   ", "not.a.jwt", "a.b"):
        with pytest.raises(TokenValidationError):
            decode_access_token(bad)

    expired_token = create_access_token(user_id, expires_delta=timedelta(seconds=-5))
    with pytest.raises(TokenValidationError):
        decode_access_token(expired_token)

    wrong_sig_token = jwt.encode(
        {
            "sub": str(user_id),
            "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
        },
        "a-completely-different-secret-key-32bytes",
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(TokenValidationError):
        decode_access_token(wrong_sig_token)

    wrong_alg_token = jwt.encode(
        {
            "sub": str(user_id),
            "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS512",
    )
    with pytest.raises(TokenValidationError):
        decode_access_token(wrong_alg_token)

    missing_sub_token = jwt.encode(
        {"exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp())},
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(TokenValidationError):
        decode_access_token(missing_sub_token)

    non_uuid_sub_token = jwt.encode(
        {
            "sub": "not-a-valid-uuid",
            "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )
    with pytest.raises(TokenValidationError):
        decode_access_token(non_uuid_sub_token)


def test_get_current_user_valid_token_retrieves_db_user() -> None:
    user_id = uuid4()
    token = create_access_token(user_id)
    user_row = {
        "id": user_id,
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "created_at": datetime.now(UTC),
    }
    conn = FakeAuthConnection(side_effects=[user_row])
    protected_app = _build_protected_test_app(conn)

    with TestClient(protected_app) as client:
        response = client.get(
            "/protected",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert response.json() == {
        "user_id": str(user_id),
        "email": "suhani@example.com",
        "full_name": "Suhani Sagar",
    }
    assert conn.executed[0][1] == (user_id,)


def test_get_current_user_ignores_client_supplied_user_id() -> None:
    token_user_id = uuid4()
    spoofed_user_id = uuid4()
    token = create_access_token(token_user_id)
    user_row = {
        "id": token_user_id,
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "created_at": datetime.now(UTC),
    }
    conn = FakeAuthConnection(side_effects=[user_row])
    protected_app = _build_protected_test_app(conn)

    with TestClient(protected_app) as client:
        response = client.get(
            f"/protected?user_id={spoofed_user_id}",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    assert response.json()["user_id"] == str(token_user_id)
    assert response.json()["user_id"] != str(spoofed_user_id)


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic abc123"},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer malformed-token"},
    ],
)
def test_get_current_user_rejects_missing_and_malformed_tokens_with_401(
    headers: dict[str, str],
) -> None:
    conn = FakeAuthConnection()
    protected_app = _build_protected_test_app(conn)

    with TestClient(protected_app) as client:
        response = client.get("/protected", headers=headers)

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Bearer"
    assert conn.executed == []


def test_get_current_user_rejects_expired_wrong_sig_and_missing_sub_with_401() -> None:
    user_id = uuid4()
    expired = create_access_token(user_id, expires_delta=timedelta(seconds=-1))
    wrong_sig = jwt.encode(
        {
            "sub": str(user_id),
            "exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
        },
        "another-secret-key-at-least-32-bytes-long",
        algorithm=settings.jwt_algorithm,
    )
    missing_sub = jwt.encode(
        {"exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp())},
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )

    conn = FakeAuthConnection()
    protected_app = _build_protected_test_app(conn)

    with TestClient(protected_app) as client:
        for bad_token in (expired, wrong_sig, missing_sub):
            response = client.get(
                "/protected",
                headers={"Authorization": f"Bearer {bad_token}"},
            )
            assert response.status_code == 401
            assert response.json() == {"detail": "Could not validate credentials."}
            assert settings.jwt_secret_key.get_secret_value() not in response.text


def test_get_current_user_rejects_nonexistent_user_with_401() -> None:
    missing_user_id = uuid4()
    token = create_access_token(missing_user_id)
    conn = FakeAuthConnection(side_effects=[None])
    protected_app = _build_protected_test_app(conn)

    with TestClient(protected_app) as client:
        response = client.get(
            "/protected",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 401
    assert response.json() == {"detail": "Could not validate credentials."}
    assert conn.executed[0][1] == (missing_user_id,)


def test_get_current_user_sanitizes_database_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    user_id = uuid4()
    token = create_access_token(user_id)
    conn = FakeAuthConnection(
        side_effects=[psycopg.OperationalError("secret host 10.0.0.42 unreachable")]
    )
    protected_app = _build_protected_test_app(conn)
    caplog.set_level(logging.ERROR)

    with TestClient(protected_app) as client:
        response = client.get(
            "/protected",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected internal error occurred."}
    assert "10.0.0.42" not in response.text
    assert settings.jwt_secret_key.get_secret_value() not in caplog.text


def test_login_issued_token_works_with_get_current_user_dependency() -> None:
    from app.core.security import hash_password

    user_id = uuid4()
    now = datetime.now(UTC)
    stored_hash = hash_password("StrongPass123")
    login_row = {
        "id": user_id,
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "password_hash": stored_hash,
        "created_at": now,
    }
    lookup_row = {
        "id": user_id,
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "created_at": now,
    }
    conn = FakeAuthConnection(side_effects=[login_row, None, lookup_row])
    test_app = FastAPI()
    test_app.include_router(auth_router, prefix="/api/v1")

    @test_app.get("/_test_me_lm23")
    def _test_me(
        current_user: Annotated[UserResponse, Depends(get_current_user)],
    ) -> dict[str, str]:
        return {"id": str(current_user.id)}

    def _override_db():
        yield conn

    test_app.dependency_overrides[get_db_connection] = _override_db
    with TestClient(test_app) as client:
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": "suhani@example.com", "password": "StrongPass123"},
        )
        assert login_resp.status_code == 200
        access_token = login_resp.json()["access_token"]

        me_resp = client.get(
            "/_test_me_lm23",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        assert me_resp.status_code == 200
        assert UUID(me_resp.json()["id"]) == user_id
