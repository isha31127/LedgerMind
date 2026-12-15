from datetime import UTC, date, datetime
from decimal import Decimal
import io
import os
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, UploadFile
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb
import pytest
from starlette.datastructures import Headers

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from app.core.authorization import PermissionCode, RoleName
from app.core.exceptions import register_exception_handlers
from app.core.logging_config import request_id_var
from app.core.security import create_access_token, hash_password
from app.db.connection import get_db_connection
from app.modules.accounts.request_schema import AccountCreateRequest
from app.modules.accounts.schema import AccountUpdate
from app.modules.accounts.service import AccountService
from app.modules.audit.repository import AuditRepository
from app.modules.audit.router import router as audit_router
from app.modules.audit.schema import AuditActorType, AuditOutcome
from app.modules.audit.service import AuditService
from app.modules.auth.router import router as auth_router
from app.modules.auth.schema import UserLoginRequest, UserRegisterRequest
from app.modules.auth.service import AuthService, InvalidCredentialsError
from app.modules.budgets.schema import BudgetCreate, BudgetUpdate
from app.modules.budgets.service import BudgetService
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.schema import CategoryUpdate
from app.modules.categories.service import CategoryService
from app.modules.goals.schema import ContributionCreate, GoalCreate, GoalUpdate
from app.modules.goals.service import GoalService
from app.modules.statements.schema import StatementUploadStatusUpdate
from app.modules.statements.service import LocalStatementStorage, StatementService
from app.modules.transactions.request_schema import TransactionCreateRequest
from app.modules.transactions.schema import TransactionUpdate
from app.modules.transactions.service import TransactionService
from app.modules.users.service import UserAdminService
from app.schemas.enums import (
    AccountType,
    CategoryTransactionType,
    StatementUploadStatus,
    TransactionSource,
    TransactionType,
)
from tests.modules.conftest import FakeConnection


def _user_row(user_id: UUID | None = None, email: str = "suhani@example.com") -> dict:
    return {
        "id": user_id or uuid4(),
        "full_name": "Suhani Sagar",
        "email": email,
        "password_hash": hash_password("StrongPassword123"),
        "created_at": datetime.now(UTC),
    }


def _find_queries(conn: FakeConnection, fragment: str):
    return [q for q in conn.executed if fragment in str(q.query)]


def test_registration_and_login_record_authentication_events_and_audit_logs() -> None:
    user_id = uuid4()
    created_user = _user_row(user_id=user_id)
    req_token = request_id_var.set(str(uuid4()))

    try:
        # 1. Successful registration writes authentication_events + audit_logs
        reg_conn = FakeConnection(side_effects=[None, created_user])
        auth_service = AuthService()
        auth_service.register_user(
            reg_conn,
            UserRegisterRequest(
                full_name="Suhani Sagar",
                email="suhani@example.com",
                password="StrongPassword123",
            ),
            client_ip="203.0.113.10",
            user_agent="pytest-agent/1.0",
        )
        assert reg_conn.committed == 1
        auth_inserts = _find_queries(reg_conn, "INSERT INTO authentication_events")
        audit_inserts = _find_queries(reg_conn, "INSERT INTO audit_logs")
        assert len(auth_inserts) == 1
        assert auth_inserts[0].params[0] == user_id
        assert auth_inserts[0].params[1] == "REGISTRATION"
        assert auth_inserts[0].params[2] == "SUCCESS"
        assert auth_inserts[0].params[3] == "203.0.113.10"
        assert len(audit_inserts) == 1
        assert audit_inserts[0].params[0] == user_id
        assert audit_inserts[0].params[2] == "USER_REGISTERED"
        assert audit_inserts[0].params[3] == "USER"
        assert audit_inserts[0].params[4] == user_id

        # 2. Successful login records LOGIN / SUCCESS
        login_ok_conn = FakeConnection(side_effects=[created_user])
        auth_service.login_user(
            login_ok_conn,
            UserLoginRequest(email="suhani@example.com", password="StrongPassword123"),
            client_ip="203.0.113.10",
            user_agent="pytest-agent/1.0",
        )
        assert login_ok_conn.committed == 1
        ok_events = _find_queries(login_ok_conn, "INSERT INTO authentication_events")
        assert len(ok_events) == 1
        assert ok_events[0].params[0] == user_id
        assert ok_events[0].params[1] == "LOGIN"
        assert ok_events[0].params[2] == "SUCCESS"
        assert "StrongPassword123" not in str(ok_events[0].params)

        # 3. Failed login (wrong password) records LOGIN / FAILURE and commits before 401
        login_bad_pw_conn = FakeConnection(side_effects=[created_user])
        with pytest.raises(InvalidCredentialsError):
            auth_service.login_user(
                login_bad_pw_conn,
                UserLoginRequest(email="suhani@example.com", password="WrongPassword!"),
                client_ip="testclient",
                user_agent="pytest-agent/1.0",
            )
        assert login_bad_pw_conn.committed == 1
        bad_pw_events = _find_queries(
            login_bad_pw_conn, "INSERT INTO authentication_events"
        )
        assert len(bad_pw_events) == 1
        assert bad_pw_events[0].params[0] == user_id
        assert bad_pw_events[0].params[1] == "LOGIN"
        assert bad_pw_events[0].params[2] == "FAILURE"
        assert bad_pw_events[0].params[3] is None  # invalid 'testclient' sanitized to None
        assert bad_pw_events[0].params[5] == "invalid_credentials"
        assert "WrongPassword!" not in str(bad_pw_events[0].params)

        # 4. Failed login (unknown email) records LOGIN / FAILURE with user_id=None
        login_unknown_conn = FakeConnection(side_effects=[None])
        with pytest.raises(InvalidCredentialsError):
            auth_service.login_user(
                login_unknown_conn,
                UserLoginRequest(email="nobody@example.com", password="WrongPassword!"),
            )
        assert login_unknown_conn.committed == 1
        unknown_events = _find_queries(
            login_unknown_conn, "INSERT INTO authentication_events"
        )
        assert len(unknown_events) == 1
        assert unknown_events[0].params[0] is None
        assert unknown_events[0].params[1] == "LOGIN"
        assert unknown_events[0].params[2] == "FAILURE"
    finally:
        request_id_var.reset(req_token)


def test_financial_and_admin_mutations_record_audit_logs(tmp_path: Path) -> None:
    user_id = uuid4()
    admin_id = uuid4()
    acc_id = uuid4()
    tx_id = uuid4()
    cat_id = uuid4()
    budget_id = uuid4()
    goal_id = uuid4()
    contrib_id = uuid4()
    now = datetime.now(UTC)

    acc_row = {
        "id": acc_id,
        "user_id": user_id,
        "name": "HDFC Bank",
        "account_type": "bank",
        "balance": Decimal("1000.00"),
        "currency": "INR",
        "created_at": now,
    }
    tx_row = {
        "id": tx_id,
        "user_id": user_id,
        "account_id": acc_id,
        "statement_id": None,
        "category_id": cat_id,
        "amount": Decimal("250.00"),
        "transaction_type": "debit",
        "merchant": "Cafe",
        "description": "Lunch",
        "transaction_date": now,
        "source": "manual",
        "created_at": now,
    }
    cat_row = {
        "id": cat_id,
        "user_id": user_id,
        "name": "Food",
        "transaction_type": "debit",
        "is_system": False,
        "created_at": now,
    }
    budget_row = {
        "id": budget_id,
        "user_id": user_id,
        "category_id": cat_id,
        "limit_amount": Decimal("5000.00"),
        "period": "monthly",
        "start_date": date.today(),
        "end_date": None,
        "alert_threshold": Decimal("80.00"),
        "created_at": now,
    }
    goal_row = {
        "id": goal_id,
        "user_id": user_id,
        "title": "Emergency",
        "description": None,
        "target_amount": Decimal("10000.00"),
        "current_amount": Decimal("0.00"),
        "monthly_contribution": Decimal("1000.00"),
        "target_date": None,
        "priority": 1,
        "status": "active",
        "created_at": now,
    }

    # Accounts CRUD
    acc_svc = AccountService()
    c_acc_create = FakeConnection(side_effects=[acc_row])
    acc_svc.create_account(
        c_acc_create,
        user_id,
        AccountCreateRequest(name="HDFC Bank", account_type=AccountType.BANK),
    )
    c_acc_upd = FakeConnection(side_effects=[acc_row, {**acc_row, "name": "New"}])
    acc_svc.update_account(c_acc_upd, user_id, acc_id, AccountUpdate(name="New"))
    c_acc_del = FakeConnection(side_effects=[1])
    acc_svc.delete_account(c_acc_del, user_id, acc_id)
    acc_actions = [
        q.params[2]
        for c in (c_acc_create, c_acc_upd, c_acc_del)
        for q in _find_queries(c, "INSERT INTO audit_logs")
    ]
    assert acc_actions == ["ACCOUNT_CREATED", "ACCOUNT_UPDATED", "ACCOUNT_DELETED"]

    # Transactions CRUD
    tx_svc = TransactionService()
    c_tx_create = FakeConnection(side_effects=[acc_row, cat_row, tx_row])
    tx_svc.create_transaction(
        c_tx_create,
        user_id,
        TransactionCreateRequest(
            account_id=acc_id,
            category_id=cat_id,
            amount=Decimal("250.00"),
            transaction_type=TransactionType.DEBIT,
            transaction_date=now,
            source=TransactionSource.MANUAL,
        ),
    )
    c_tx_upd = FakeConnection(
        side_effects=[tx_row, {**tx_row, "amount": Decimal("300.00")}]
    )
    tx_svc.update_transaction(
        c_tx_upd, user_id, tx_id, TransactionUpdate(amount=Decimal("300.00"))
    )
    c_tx_del = FakeConnection(side_effects=[1])
    tx_svc.delete_transaction(c_tx_del, user_id, tx_id)
    tx_actions = [
        q.params[2]
        for c in (c_tx_create, c_tx_upd, c_tx_del)
        for q in _find_queries(c, "INSERT INTO audit_logs")
    ]
    assert tx_actions == ["TRANSACTION_CREATED", "TRANSACTION_UPDATED", "TRANSACTION_DELETED"]

    # Budgets CRUD
    b_svc = BudgetService()
    c_bud_create = FakeConnection(
        side_effects=[cat_row, {"locked": True}, None, budget_row]
    )
    b_svc.create_budget(
        c_bud_create,
        user_id,
        BudgetCreate(
            category_id=cat_id,
            limit_amount=Decimal("5000.00"),
            period="monthly",
            start_date=date.today(),
        ),
    )
    c_bud_upd = FakeConnection(
        side_effects=[
            budget_row,
            cat_row,
            {"locked": True},
            None,
            {**budget_row, "limit_amount": Decimal("6000.00")},
        ]
    )
    b_svc.update_budget(
        c_bud_upd, user_id, budget_id, BudgetUpdate(limit_amount=Decimal("6000.00"))
    )
    c_bud_del = FakeConnection(side_effects=[1])
    b_svc.delete_budget(c_bud_del, user_id, budget_id)
    bud_actions = [
        q.params[2]
        for c in (c_bud_create, c_bud_upd, c_bud_del)
        for q in _find_queries(c, "INSERT INTO audit_logs")
    ]
    assert bud_actions == ["BUDGET_CREATED", "BUDGET_UPDATED", "BUDGET_DELETED"]

    # Goals CRUD + Contribution
    g_svc = GoalService()
    c_goal_create = FakeConnection(
        side_effects=[goal_row, {"total_contributed": Decimal("0.00")}]
    )
    g_svc.create_goal(
        c_goal_create,
        user_id,
        GoalCreate(title="Emergency", target_amount=Decimal("10000.00"), priority=1),
    )
    c_goal_upd = FakeConnection(
        side_effects=[
            goal_row,
            {**goal_row, "title": "Updated"},
            {"total_contributed": Decimal("0.00")},
        ]
    )
    g_svc.update_goal(c_goal_upd, user_id, goal_id, GoalUpdate(title="Updated"))
    c_goal_contrib = FakeConnection(
        side_effects=[
            goal_row,
            {
                "id": contrib_id,
                "goal_id": goal_id,
                "amount": Decimal("500.00"),
                "contribution_date": now,
                "created_at": now,
            },
            {**goal_row, "current_amount": Decimal("500.00")},
        ]
    )
    g_svc.add_contribution(
        c_goal_contrib,
        user_id,
        goal_id,
        ContributionCreate(amount=Decimal("500.00"), contribution_date=now),
    )
    c_goal_del = FakeConnection(side_effects=[goal_row, {"total": 0}, 1])
    g_svc.delete_goal(c_goal_del, user_id, goal_id)
    goal_actions = [
        q.params[2]
        for c in (c_goal_create, c_goal_upd, c_goal_contrib, c_goal_del)
        for q in _find_queries(c, "INSERT INTO audit_logs")
    ]
    assert goal_actions == [
        "GOAL_CREATED",
        "GOAL_UPDATED",
        "GOAL_CONTRIBUTION_ADDED",
        "GOAL_DELETED",
    ]

    # Categories CRUD
    cat_svc = CategoryService()
    c_cat_create = FakeConnection(side_effects=[None, cat_row])
    cat_svc.create_category(
        c_cat_create,
        user_id,
        CategoryCreateRequest(name="Food", transaction_type=CategoryTransactionType.DEBIT),
    )
    c_cat_upd = FakeConnection(side_effects=[cat_row, None, {**cat_row, "name": "Dining"}])
    cat_svc.update_category(c_cat_upd, user_id, cat_id, CategoryUpdate(name="Dining"))
    c_cat_del = FakeConnection(side_effects=[cat_row, 1])
    cat_svc.delete_category(c_cat_del, user_id, cat_id)
    cat_actions = [
        q.params[2]
        for c in (c_cat_create, c_cat_upd, c_cat_del)
        for q in _find_queries(c, "INSERT INTO audit_logs")
    ]
    assert cat_actions == ["CATEGORY_CREATED", "CATEGORY_UPDATED", "CATEGORY_DELETED"]

    # Statements Upload + Status Update
    st_id = uuid4()
    st_row = {
        "id": st_id,
        "user_id": user_id,
        "account_id": None,
        "file_name": "stmt.csv",
        "file_type": "CSV",
        "file_path": f"{user_id}/{st_id}.csv",
        "upload_status": "VALIDATED",
        "total_transactions": 0,
        "uploaded_at": now,
    }
    st_svc = StatementService(storage=LocalStatementStorage(base_dir=tmp_path))
    c_st_upload = FakeConnection(side_effects=[st_row])
    upload = UploadFile(
        file=io.BytesIO(b"date,amount\n2026-12-01,100.00\n"),
        filename="stmt.csv",
        headers=Headers({"content-type": "text/csv"}),
    )
    st_svc.upload_statement(c_st_upload, user_id, upload)
    c_st_status = FakeConnection(
        side_effects=[st_row, {**st_row, "upload_status": "PROCESSING"}]
    )
    st_svc.update_upload_status(
        c_st_status,
        user_id,
        st_id,
        StatementUploadStatusUpdate(upload_status=StatementUploadStatus.PROCESSING),
    )
    st_actions = [
        q.params[2]
        for c in (c_st_upload, c_st_status)
        for q in _find_queries(c, "INSERT INTO audit_logs")
    ]
    assert st_actions == ["STATEMENT_UPLOADED", "STATEMENT_STATUS_UPDATED"]

    # Admin RBAC Role Assignment
    admin_svc = UserAdminService()
    c_admin = FakeConnection(
        side_effects=[{"id": user_id}, {"id": uuid4(), "name": "ADMIN"}, None, [{"name": "ADMIN"}]]
    )
    admin_svc.assign_user_role(c_admin, user_id, RoleName.ADMIN, actor_user_id=admin_id)
    role_audit = _find_queries(c_admin, "INSERT INTO audit_logs")
    assert len(role_audit) == 1
    assert role_audit[0].params[0] == admin_id
    assert role_audit[0].params[1] == "ADMIN"
    assert role_audit[0].params[2] == "ROLE_ASSIGNED"
    assert role_audit[0].params[4] == user_id


def test_audit_metadata_sanitizes_sensitive_credentials_and_financial_details() -> None:
    conn = FakeConnection()
    service = AuditService()
    actor_id = uuid4()

    service.record_audit_log(
        conn,
        actor_user_id=actor_id,
        actor_type=AuditActorType.USER,
        action="TEST_ACTION",
        resource_type="USER",
        resource_id=actor_id,
        outcome=AuditOutcome.SUCCESS,
        metadata={
            "password": "PlainTextPassword",
            "jwt_secret_key": "super-secret-jwt",
            "access_token": "eyJhbGciOi...",
            "account_number": "1234567890",
            "amount": "9999.00",
            "note": "password=inline-secret safe-text",
            "updated_fields": ["name"],
        },
    )

    inserted = conn.executed[0]
    jsonb_arg = inserted.params[8]
    assert isinstance(jsonb_arg, Jsonb)
    stored = jsonb_arg.obj
    assert stored["password"] == "[REDACTED]"
    assert stored["jwt_secret_key"] == "[REDACTED]"
    assert stored["access_token"] == "[REDACTED]"
    assert stored["account_number"] == "[REDACTED]"
    assert stored["amount"] == "[REDACTED]"
    assert "inline-secret" not in stored["note"]
    assert stored["updated_fields"] == ["name"]


def test_audit_repository_is_append_only_with_no_mutation_methods() -> None:
    assert not hasattr(AuditRepository, "update_audit_log")
    assert not hasattr(AuditRepository, "delete_audit_log")
    assert not hasattr(AuditRepository, "update_auth_event")
    assert not hasattr(AuditRepository, "delete_auth_event")


def test_audit_endpoints_rbac_and_append_only_protection() -> None:
    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(audit_router, prefix="/api/v1")
    test_app.include_router(auth_router, prefix="/api/v1")

    admin_id = uuid4()
    regular_id = uuid4()
    admin_row = _user_row(user_id=admin_id, email="admin@example.com")
    regular_row = _user_row(user_id=regular_id, email="user@example.com")
    audit_row = {
        "id": uuid4(),
        "actor_user_id": regular_id,
        "actor_type": "USER",
        "action": "ACCOUNT_DELETED",
        "resource_type": "ACCOUNT",
        "resource_id": uuid4(),
        "request_id": None,
        "trace_id": None,
        "outcome": "SUCCESS",
        "metadata": {"safe": True},
        "created_at": datetime.now(UTC),
    }

    conn = FakeConnection(
        side_effects=[
            # 1. USER blocked from GET /api/v1/audit/logs -> 403
            regular_row,
            [{"role_name": "USER", "permission_name": PermissionCode.ACCOUNT_READ.value}],
            # 2. ADMIN allowed on GET /api/v1/audit/logs -> 200
            admin_row,
            [{"role_name": "ADMIN", "permission_name": PermissionCode.LOGS_READ.value}],
            {"total": 1},
            [audit_row],
            # 3. ADMIN blocked from PATCH /api/v1/audit/logs/{id} -> 403
            admin_row,
            # 4. ADMIN blocked from DELETE /api/v1/audit/auth-events/{id} -> 403
            admin_row,
        ]
    )
    test_app.dependency_overrides[get_db_connection] = lambda: conn

    admin_token = create_access_token(admin_id)
    user_token = create_access_token(regular_id)

    try:
        with TestClient(test_app) as client:
            assert client.get("/api/v1/audit/logs").status_code == 401
            assert (
                client.get(
                    "/api/v1/audit/logs",
                    headers={"Authorization": f"Bearer {user_token}"},
                ).status_code
                == 403
            )
            ok_resp = client.get(
                "/api/v1/audit/logs",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert ok_resp.status_code == 200
            assert ok_resp.json()["items"][0]["action"] == "ACCOUNT_DELETED"

            patch_resp = client.patch(
                f"/api/v1/audit/logs/{audit_row['id']}",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert patch_resp.status_code == 403

            del_resp = client.delete(
                f"/api/v1/audit/auth-events/{uuid4()}",
                headers={"Authorization": f"Bearer {admin_token}"},
            )
            assert del_resp.status_code == 403
    finally:
        test_app.dependency_overrides.clear()
