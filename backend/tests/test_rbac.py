from datetime import UTC, datetime, timedelta
import os
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from app.core.authorization import (
    PermissionCode,
    ROLE_PERMISSIONS,
    RoleName,
    ensure_resource_owner,
)
from app.core.exceptions import (
    ForbiddenOperationError,
    ResourceNotFoundError,
    register_exception_handlers,
)
from app.core.security import create_access_token
from app.db.connection import get_db_connection
from app.db.migration_runner import get_migration_files
from app.modules.accounts.router import router as accounts_router
from app.modules.auth.router import router as auth_router
from app.modules.auth.schema import UserResponse
from app.modules.budgets.router import router as budgets_router
from app.modules.goals.router import router as goals_router
from app.modules.transactions.router import router as transactions_router
from app.modules.users.router import admin_router, users_router
from tests.modules.conftest import FakeConnection


def _user_row(
    user_id: UUID | None = None,
    *,
    full_name: str = "Standard User",
    email: str = "user@example.com",
) -> dict:
    return {
        "id": user_id or uuid4(),
        "full_name": full_name,
        "email": email,
        "created_at": datetime.now(UTC),
    }


def _rbac_rows(role: RoleName) -> list[dict]:
    return [
        {"role_name": role.value, "permission_name": perm.value}
        for perm in sorted(ROLE_PERMISSIONS[role], key=lambda item: item.value)
    ]


def _build_rbac_test_app() -> FastAPI:
    test_app = FastAPI()
    register_exception_handlers(test_app)
    for r in (
        auth_router,
        users_router,
        admin_router,
        accounts_router,
        transactions_router,
        budgets_router,
        goals_router,
    ):
        test_app.include_router(r, prefix="/api/v1")
    return test_app


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/users/me"),
        ("GET", "/api/v1/admin/users"),
        ("GET", "/api/v1/admin/roles"),
        ("POST", f"/api/v1/admin/users/{uuid4()}/roles"),
        ("GET", "/api/v1/accounts"),
        ("GET", "/api/v1/transactions"),
        ("GET", "/api/v1/budgets"),
        ("GET", "/api/v1/goals"),
    ],
)
def test_unauthenticated_requests_return_401(method: str, path: str) -> None:
    app = _build_rbac_test_app()
    conn = FakeConnection()
    app.dependency_overrides[get_db_connection] = lambda: conn
    try:
        with TestClient(app) as client:
            resp = client.request(method, path)
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 401
    assert resp.headers.get("www-authenticate") == "Bearer"


def test_invalid_and_expired_tokens_return_401() -> None:
    app = _build_rbac_test_app()
    conn = FakeConnection()
    app.dependency_overrides[get_db_connection] = lambda: conn
    expired_token = create_access_token(
        uuid4(), expires_delta=timedelta(minutes=-5)
    )

    try:
        with TestClient(app) as client:
            bad_resp = client.get(
                "/api/v1/users/me",
                headers={"Authorization": "Bearer not-a-valid-jwt"},
            )
            exp_resp = client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {expired_token}"},
            )
    finally:
        app.dependency_overrides.clear()

    assert bad_resp.status_code == 401
    assert exp_resp.status_code == 401


def test_user_can_access_user_endpoint_but_not_admin_endpoints() -> None:
    user = _user_row()
    token = create_access_token(user["id"])
    app = _build_rbac_test_app()
    conn = FakeConnection(
        side_effects=[
            # 1. GET /api/v1/users/me -> 200
            user,
            _rbac_rows(RoleName.USER),
            # 2. GET /api/v1/admin/users -> 403
            user,
            _rbac_rows(RoleName.USER),
            # 3. GET /api/v1/admin/roles -> 403
            user,
            _rbac_rows(RoleName.USER),
            # 4. POST /api/v1/admin/users/{id}/roles -> 403
            user,
            _rbac_rows(RoleName.USER),
        ]
    )
    app.dependency_overrides[get_db_connection] = lambda: conn

    try:
        with TestClient(app) as client:
            me_resp = client.get(
                "/api/v1/users/me",
                headers={"Authorization": f"Bearer {token}"},
            )
            admin_users_resp = client.get(
                "/api/v1/admin/users",
                headers={"Authorization": f"Bearer {token}"},
            )
            admin_roles_resp = client.get(
                "/api/v1/admin/roles",
                headers={"Authorization": f"Bearer {token}"},
            )
            assign_resp = client.post(
                f"/api/v1/admin/users/{user['id']}/roles",
                headers={"Authorization": f"Bearer {token}"},
                json={"role": "ADMIN"},
            )
    finally:
        app.dependency_overrides.clear()

    assert me_resp.status_code == 200
    assert me_resp.json()["roles"] == ["USER"]
    assert PermissionCode.ACCOUNT_READ.value in me_resp.json()["permissions"]
    assert PermissionCode.USER_MANAGE.value not in me_resp.json()["permissions"]
    assert admin_users_resp.status_code == 403
    assert admin_roles_resp.status_code == 403
    assert assign_resp.status_code == 403


def test_admin_can_access_admin_endpoints_without_implicit_financial_access() -> None:
    admin = _user_row(full_name="Platform Admin", email="admin@example.com")
    target_user = _user_row(full_name="Bob", email="bob@example.com")
    admin_token = create_access_token(admin["id"])
    role_row = {
        "id": uuid4(),
        "name": "ADMIN",
        "description": "Platform administrator",
        "created_at": datetime.now(UTC),
    }
    user_summary_row = {
        "id": target_user["id"],
        "full_name": target_user["full_name"],
        "email": target_user["email"],
        "created_at": target_user["created_at"],
        "roles": ["USER"],
    }

    app = _build_rbac_test_app()
    conn = FakeConnection(
        side_effects=[
            # 1. GET /api/v1/admin/roles -> 200
            admin,
            _rbac_rows(RoleName.ADMIN),
            [role_row],
            # 2. GET /api/v1/admin/users -> 200
            admin,
            _rbac_rows(RoleName.ADMIN),
            {"total": 1},
            [user_summary_row],
            # 3. POST /api/v1/admin/users/{target_id}/roles -> 200
            admin,
            _rbac_rows(RoleName.ADMIN),
            {"id": target_user["id"]},
            role_row,
            None,
            None,
            [{"name": "USER"}, {"name": "ADMIN"}],
            # 4. ADMIN-only identity lacks account:read on private accounts -> 403
            admin,
            _rbac_rows(RoleName.ADMIN),
            # 5. ADMIN-only identity lacks budget:read on private budgets -> 403
            admin,
            _rbac_rows(RoleName.ADMIN),
        ]
    )
    app.dependency_overrides[get_db_connection] = lambda: conn

    try:
        with TestClient(app) as client:
            roles_resp = client.get(
                "/api/v1/admin/roles",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            users_resp = client.get(
                "/api/v1/admin/users",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            grant_resp = client.post(
                f"/api/v1/admin/users/{target_user['id']}/roles",
                headers={"Authorization": f"Bearer {admin_token}"},
                json={"role": "ADMIN"},
            )
            acct_resp = client.get(
                "/api/v1/accounts",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            budget_resp = client.get(
                "/api/v1/budgets",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
    finally:
        app.dependency_overrides.clear()

    assert roles_resp.status_code == 200
    assert roles_resp.json()[0]["name"] == "ADMIN"
    assert users_resp.status_code == 200
    assert users_resp.json()["items"][0]["roles"] == ["USER"]
    assert grant_resp.status_code == 200
    assert sorted(grant_resp.json()["roles"]) == ["ADMIN", "USER"]
    assert acct_resp.status_code == 403
    assert budget_resp.status_code == 403


def test_user_cannot_escalate_privileges_via_headers_query_or_register_body() -> None:
    user = _user_row()
    token = create_access_token(user["id"])
    app = _build_rbac_test_app()
    conn = FakeConnection(
        side_effects=[
            # Attempt spoofed headers / query params on /admin/users -> 403
            user,
            _rbac_rows(RoleName.USER),
        ]
    )
    app.dependency_overrides[get_db_connection] = lambda: conn

    try:
        with TestClient(app) as client:
            spoof_headers_resp = client.get(
                "/api/v1/admin/users?role=ADMIN",
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Role": "ADMIN",
                    "X-Roles": "ADMIN",
                },
            )
            spoof_reg_resp = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "Attacker",
                    "email": "attacker@example.com",
                    "password": "StrongPassword123",
                    "role": "ADMIN",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert spoof_headers_resp.status_code == 403
    assert spoof_reg_resp.status_code == 422


def test_register_assigns_default_user_role_in_db_transaction() -> None:
    app = _build_rbac_test_app()
    created_row = _user_row(full_name="New User", email="newuser@example.com")
    conn = FakeConnection(side_effects=[None, created_row])
    app.dependency_overrides[get_db_connection] = lambda: conn

    try:
        with TestClient(app) as client:
            resp = client.post(
                "/api/v1/auth/register",
                json={
                    "full_name": "New User",
                    "email": "newuser@example.com",
                    "password": "StrongPassword123",
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 201
    assert conn.committed == 1
    role_inserts = [
        q for q in conn.executed if "INSERT INTO user_roles" in str(q.query)
    ]
    assert len(role_inserts) == 1
    assert role_inserts[0].params == (created_row["id"], "USER")


def test_ensure_resource_owner_and_rbac_migration() -> None:
    owner_id = uuid4()
    other_id = uuid4()
    caller = UserResponse(
        id=owner_id,
        full_name="Owner",
        email="owner@example.com",
        created_at=datetime.now(UTC),
    )

    ensure_resource_owner(owner_id, caller)
    with pytest.raises(ResourceNotFoundError):
        ensure_resource_owner(other_id, caller)
    with pytest.raises(ForbiddenOperationError):
        ensure_resource_owner(other_id, caller, raise_forbidden=True)

    migrations = dict(get_migration_files())
    assert "004" in migrations
    sql_text = migrations["004"].read_text(encoding="utf-8")
    assert "'USER'" in sql_text
    assert "'ADMIN'" in sql_text
    assert "INSERT INTO permissions" in sql_text
    assert "INSERT INTO role_permissions" in sql_text
    assert "INSERT INTO user_roles" in sql_text
