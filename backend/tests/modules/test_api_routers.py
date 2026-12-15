from datetime import UTC, datetime, timedelta
from decimal import Decimal
import os
from unittest.mock import patch
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from typing import Annotated

from fastapi import Depends

from app.core.authorization import (
    AuthorizationContext,
    ROLE_PERMISSIONS,
    RoleName,
    get_authorization_context,
)
from app.core.dependencies import get_current_user
from app.core.security import create_access_token
from app.db.connection import get_db_connection
from app.main import app
from app.modules.auth.schema import UserResponse
from tests.modules.conftest import FakeConnection


def _auth_user_row(user_id=None) -> dict:
    return {
        "id": user_id or uuid4(),
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "created_at": datetime.now(UTC),
    }


def _account_row(user_id, account_id=None, name="HDFC Bank") -> dict:
    return {
        "id": account_id or uuid4(),
        "user_id": user_id,
        "name": name,
        "account_type": "bank",
        "balance": Decimal("25000.50"),
        "currency": "INR",
        "created_at": datetime.now(UTC),
    }


def _category_row(user_id=None, category_id=None, name="Snacks", is_system=False) -> dict:
    return {
        "id": category_id or uuid4(),
        "user_id": user_id,
        "name": name,
        "transaction_type": "debit",
        "is_system": is_system,
        "created_at": datetime.now(UTC),
    }


def _tx_row(user_id, account_id, category_id=None, tx_id=None) -> dict:
    return {
        "id": tx_id or uuid4(),
        "user_id": user_id,
        "account_id": account_id,
        "statement_id": None,
        "category_id": category_id,
        "amount": Decimal("450.75"),
        "transaction_type": "debit",
        "merchant": "Blue Tokai",
        "description": "Coffee",
        "transaction_date": datetime.now(UTC),
        "source": "manual",
        "created_at": datetime.now(UTC),
    }


def _client_with_conn(conn: FakeConnection) -> TestClient:
    def _override_db():
        yield conn

    def _override_authz(
        current_user: Annotated[UserResponse, Depends(get_current_user)],
    ) -> AuthorizationContext:
        return AuthorizationContext(
            user=current_user,
            roles=frozenset({RoleName.USER.value}),
            permissions=frozenset(
                perm.value for perm in ROLE_PERMISSIONS[RoleName.USER]
            ),
        )

    app.dependency_overrides[get_db_connection] = _override_db
    app.dependency_overrides[get_authorization_context] = _override_authz
    return TestClient(app)


def test_all_lm06_routes_registered_in_openapi() -> None:
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        TestClient(app) as client,
    ):
        resp = client.get("/openapi.json")

    assert resp.status_code == 200
    paths = resp.json()["paths"]
    assert set(paths["/api/v1/accounts"].keys()) >= {"get", "post"}
    assert set(paths["/api/v1/accounts/{account_id}"].keys()) >= {"get", "patch", "delete"}
    assert set(paths["/api/v1/categories"].keys()) >= {"get", "post"}
    assert set(paths["/api/v1/categories/{category_id}"].keys()) >= {"get", "patch", "delete"}
    assert set(paths["/api/v1/transactions"].keys()) >= {"get", "post"}
    assert set(paths["/api/v1/transactions/{transaction_id}"].keys()) >= {"get", "patch", "delete"}


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/accounts"),
        ("POST", "/api/v1/accounts"),
        ("GET", f"/api/v1/accounts/{uuid4()}"),
        ("PATCH", f"/api/v1/accounts/{uuid4()}"),
        ("DELETE", f"/api/v1/accounts/{uuid4()}"),
        ("GET", "/api/v1/categories"),
        ("POST", "/api/v1/categories"),
        ("GET", f"/api/v1/categories/{uuid4()}"),
        ("PATCH", f"/api/v1/categories/{uuid4()}"),
        ("DELETE", f"/api/v1/categories/{uuid4()}"),
        ("GET", "/api/v1/transactions"),
        ("POST", "/api/v1/transactions"),
        ("GET", f"/api/v1/transactions/{uuid4()}"),
        ("PATCH", f"/api/v1/transactions/{uuid4()}"),
        ("DELETE", f"/api/v1/transactions/{uuid4()}"),
    ],
)
def test_all_lm06_endpoints_require_authentication(method: str, path: str) -> None:
    conn = FakeConnection()
    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            resp = client.request(method, path)
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"


def test_accounts_http_crud_and_error_cases() -> None:
    user = _auth_user_row()
    user_id = user["id"]
    token = create_access_token(user_id)
    headers = {"Authorization": f"Bearer {token}"}
    acc = _account_row(user_id)
    acc_id = acc["id"]
    acc_updated = {**acc, "name": "HDFC Salary"}

    conn = FakeConnection(
        side_effects=[
            # 1. POST /accounts
            user,
            acc,
            None,
            # 2. GET /accounts
            user,
            {"total": 1},
            [acc],
            # 3. GET /accounts/{id}
            user,
            acc,
            # 4. GET /accounts/{other_id} -> 404
            user,
            None,
            # 5. PATCH /accounts/{id}
            user,
            acc,
            acc_updated,
            None,
            # 6. DELETE /accounts/{id} -> 204
            user,
            1,
            None,
            # 7. DELETE /accounts/{id} FK conflict -> 409
            user,
            psycopg.errors.ForeignKeyViolation("fk_tx_acc"),
            # 8. POST spoofed user_id -> 422 (after auth dependency)
            user,
        ]
    )

    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            r_create = client.post(
                "/api/v1/accounts",
                headers=headers,
                json={
                    "name": "HDFC Bank",
                    "account_type": "bank",
                    "balance": "25000.50",
                    "currency": "INR",
                },
            )
            assert r_create.status_code == 201
            assert r_create.json()["user_id"] == str(user_id)

            r_list = client.get("/api/v1/accounts?page=1&page_size=10", headers=headers)
            assert r_list.status_code == 200
            assert r_list.json()["total"] == 1
            assert r_list.json()["total_pages"] == 1

            r_get = client.get(f"/api/v1/accounts/{acc_id}", headers=headers)
            assert r_get.status_code == 200
            assert r_get.json()["id"] == str(acc_id)

            r_other = client.get(f"/api/v1/accounts/{uuid4()}", headers=headers)
            assert r_other.status_code == 404

            r_patch = client.patch(
                f"/api/v1/accounts/{acc_id}",
                headers=headers,
                json={"name": "HDFC Salary"},
            )
            assert r_patch.status_code == 200
            assert r_patch.json()["name"] == "HDFC Salary"

            r_del = client.delete(f"/api/v1/accounts/{acc_id}", headers=headers)
            assert r_del.status_code == 204

            r_del_conflict = client.delete(f"/api/v1/accounts/{acc_id}", headers=headers)
            assert r_del_conflict.status_code == 409

            r_spoof = client.post(
                "/api/v1/accounts",
                headers=headers,
                json={
                    "user_id": str(uuid4()),
                    "name": "Spoof",
                    "account_type": "bank",
                },
            )
            assert r_spoof.status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_categories_http_crud_system_protection_and_conflicts() -> None:
    user = _auth_user_row()
    user_id = user["id"]
    token = create_access_token(user_id)
    headers = {"Authorization": f"Bearer {token}"}
    sys_cat = _category_row(user_id=None, name="Groceries", is_system=True)
    custom_cat = _category_row(user_id=user_id, name="Snacks", is_system=False)
    custom_updated = {**custom_cat, "name": "Cafes"}

    conn = FakeConnection(
        side_effects=[
            # 1. POST /categories -> 201
            user,
            None,
            custom_cat,
            None,
            # 2. POST duplicate -> 409
            user,
            {"id": custom_cat["id"]},
            # 3. GET /categories -> 200
            user,
            {"total": 2},
            [sys_cat, custom_cat],
            # 4. GET /categories/{sys_id} -> 200
            user,
            sys_cat,
            # 5. PATCH /categories/{sys_id} -> 403
            user,
            sys_cat,
            # 6. PATCH /categories/{custom_id} -> 200
            user,
            custom_cat,
            None,
            custom_updated,
            None,
            # 7. DELETE /categories/{sys_id} -> 403
            user,
            sys_cat,
            # 8. DELETE /categories/{custom_id} referenced -> 409
            user,
            custom_cat,
            psycopg.errors.ForeignKeyViolation("fk_tx_cat"),
            # 9. DELETE /categories/{custom_id} -> 204
            user,
            custom_cat,
            1,
            None,
        ]
    )

    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            r_create = client.post(
                "/api/v1/categories",
                headers=headers,
                json={"name": "Snacks", "transaction_type": "debit"},
            )
            assert r_create.status_code == 201
            assert r_create.json()["is_system"] is False

            r_dup = client.post(
                "/api/v1/categories",
                headers=headers,
                json={"name": "Snacks", "transaction_type": "debit"},
            )
            assert r_dup.status_code == 409

            r_list = client.get("/api/v1/categories", headers=headers)
            assert r_list.status_code == 200
            assert r_list.json()["total"] == 2

            r_get_sys = client.get(f"/api/v1/categories/{sys_cat['id']}", headers=headers)
            assert r_get_sys.status_code == 200
            assert r_get_sys.json()["is_system"] is True

            r_patch_sys = client.patch(
                f"/api/v1/categories/{sys_cat['id']}",
                headers=headers,
                json={"name": "Hacked"},
            )
            assert r_patch_sys.status_code == 403

            r_patch_custom = client.patch(
                f"/api/v1/categories/{custom_cat['id']}",
                headers=headers,
                json={"name": "Cafes"},
            )
            assert r_patch_custom.status_code == 200
            assert r_patch_custom.json()["name"] == "Cafes"

            r_del_sys = client.delete(f"/api/v1/categories/{sys_cat['id']}", headers=headers)
            assert r_del_sys.status_code == 403

            r_del_ref = client.delete(f"/api/v1/categories/{custom_cat['id']}", headers=headers)
            assert r_del_ref.status_code == 409

            r_del_ok = client.delete(f"/api/v1/categories/{custom_cat['id']}", headers=headers)
            assert r_del_ok.status_code == 204
    finally:
        app.dependency_overrides.clear()


def test_transactions_http_crud_filtering_and_error_cases() -> None:
    user = _auth_user_row()
    user_id = user["id"]
    token = create_access_token(user_id)
    headers = {"Authorization": f"Bearer {token}"}
    acc = _account_row(user_id)
    cat = _category_row(user_id=None, is_system=True)
    tx = _tx_row(user_id, acc["id"], cat["id"])
    tx_cleared = {**tx, "category_id": None, "amount": Decimal("500.00")}
    now = datetime.now(UTC)

    conn = FakeConnection(
        side_effects=[
            # 1. POST /transactions -> 201
            user,
            acc,
            cat,
            tx,
            None,
            # 2. POST /transactions invalid account -> 404
            user,
            None,
            # 3. GET /transactions with filters -> 200
            user,
            {"total": 1},
            [tx],
            # 4. GET /transactions invalid date range -> 400 (auth lookup only)
            user,
            # 5. GET /transactions/{id} -> 200
            user,
            tx,
            # 6. PATCH /transactions/{id} clearing category_id -> 200
            user,
            tx,
            tx_cleared,
            None,
            # 7. DELETE /transactions/{id} -> 204
            user,
            1,
            None,
            # 8. DELETE /transactions/{id} DB error -> 500
            user,
            psycopg.OperationalError("secret host 10.0.0.12 down"),
            # 9. POST zero amount -> 422 (after auth dependency)
            user,
        ]
    )

    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            _client_with_conn(conn) as client,
        ):
            r_create = client.post(
                "/api/v1/transactions",
                headers=headers,
                json={
                    "account_id": str(acc["id"]),
                    "category_id": str(cat["id"]),
                    "amount": "450.75",
                    "transaction_type": "debit",
                    "merchant": "Blue Tokai",
                    "description": "Coffee",
                    "transaction_date": now.isoformat(),
                    "source": "manual",
                },
            )
            assert r_create.status_code == 201
            assert r_create.json()["user_id"] == str(user_id)

            r_bad_acc = client.post(
                "/api/v1/transactions",
                headers=headers,
                json={
                    "account_id": str(uuid4()),
                    "amount": "10.00",
                    "transaction_type": "debit",
                    "transaction_date": now.isoformat(),
                    "source": "manual",
                },
            )
            assert r_bad_acc.status_code == 404

            start_str = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            end_str = (now + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
            r_list = client.get(
                f"/api/v1/transactions?account_id={acc['id']}&transaction_type=debit"
                f"&start_date={start_str}&end_date={end_str}&page=1&page_size=20",
                headers=headers,
            )
            assert r_list.status_code == 200
            assert r_list.json()["total"] == 1

            r_bad_dates = client.get(
                f"/api/v1/transactions?start_date={end_str}&end_date={start_str}",
                headers=headers,
            )
            assert r_bad_dates.status_code == 400
            assert r_bad_dates.json() == {
                "detail": "start_date cannot be later than end_date."
            }

            r_get = client.get(f"/api/v1/transactions/{tx['id']}", headers=headers)
            assert r_get.status_code == 200

            r_patch = client.patch(
                f"/api/v1/transactions/{tx['id']}",
                headers=headers,
                json={"category_id": None, "amount": "500.00"},
            )
            assert r_patch.status_code == 200
            assert r_patch.json()["category_id"] is None
            assert r_patch.json()["amount"] == "500.00"

            r_del = client.delete(f"/api/v1/transactions/{tx['id']}", headers=headers)
            assert r_del.status_code == 204

            r_db_err = client.delete(f"/api/v1/transactions/{tx['id']}", headers=headers)
            assert r_db_err.status_code == 500
            assert "10.0.0.12" not in r_db_err.text

            r_zero = client.post(
                "/api/v1/transactions",
                headers=headers,
                json={
                    "account_id": str(acc["id"]),
                    "amount": "0.00",
                    "transaction_type": "debit",
                    "transaction_date": now.isoformat(),
                    "source": "manual",
                },
            )
            assert r_zero.status_code == 422
    finally:
        app.dependency_overrides.clear()
