from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AppError,
    BusinessValidationError,
    ConflictError,
    DatabaseOperationError,
    ForbiddenOperationError,
    ResourceNotFoundError,
    register_exception_handlers,
)
from app.modules.accounts.request_schema import AccountCreateRequest
from app.modules.accounts.schema import AccountUpdate
from app.modules.accounts.service import AccountService
from app.schemas.enums import AccountType
from app.schemas.pagination import PaginationParams
from tests.modules.conftest import FakeConnection


def _account_row(*, user_id=None, account_id=None, name="HDFC Bank", balance=Decimal("1000.00")) -> dict:
    return {
        "id": account_id or uuid4(),
        "user_id": user_id or uuid4(),
        "name": name,
        "account_type": "bank",
        "balance": balance,
        "currency": "INR",
        "created_at": datetime.now(UTC),
    }


def test_create_account_commits_and_binds_authenticated_user() -> None:
    user_id = uuid4()
    row = _account_row(user_id=user_id, name="Primary Bank", balance=Decimal("2500.50"))
    conn = FakeConnection(side_effects=[row])
    service = AccountService()

    result = service.create_account(
        conn,
        user_id,
        AccountCreateRequest(
            name="Primary Bank",
            account_type=AccountType.BANK,
            balance=Decimal("2500.50"),
            currency="inr",
        ),
    )

    assert result.user_id == user_id
    assert result.name == "Primary Bank"
    assert result.currency == "INR"
    assert conn.committed == 1
    assert conn.rolled_back == 0
    assert user_id in conn.executed[0].params


def test_list_accounts_uses_db_pagination_and_user_scope() -> None:
    user_id = uuid4()
    rows = [_account_row(user_id=user_id), _account_row(user_id=user_id)]
    conn = FakeConnection(side_effects=[{"total": 5}, rows])
    service = AccountService()

    page = service.list_accounts(conn, user_id, PaginationParams(page=2, page_size=2))

    assert page.total == 5
    assert page.page == 2
    assert page.page_size == 2
    assert page.total_pages == 3
    assert len(page.items) == 2
    assert conn.executed[1].params == (user_id, 2, 2)


def test_get_account_enforces_ownership() -> None:
    user_id = uuid4()
    account_id = uuid4()
    conn = FakeConnection(side_effects=[None])
    service = AccountService()

    with pytest.raises(ResourceNotFoundError) as exc_info:
        service.get_account(conn, user_id, account_id)
    assert exc_info.value.status_code == 404
    assert conn.executed[0].params == (account_id, user_id)


def test_update_account_partial_and_empty_update() -> None:
    user_id = uuid4()
    account_id = uuid4()
    existing = _account_row(user_id=user_id, account_id=account_id, name="Old")
    updated = {**existing, "name": "New Name"}
    conn = FakeConnection(side_effects=[existing, updated])
    service = AccountService()

    res = service.update_account(conn, user_id, account_id, AccountUpdate(name="New Name"))
    assert res.name == "New Name"
    assert conn.committed == 1

    conn_empty = FakeConnection(side_effects=[existing])
    res_empty = service.update_account(conn_empty, user_id, account_id, AccountUpdate())
    assert res_empty.name == "Old"
    assert conn_empty.committed == 0
    assert len(conn_empty.executed) == 1


def test_delete_account_handles_not_found_and_fk_conflict() -> None:
    user_id = uuid4()
    account_id = uuid4()
    conn_ok = FakeConnection(side_effects=[1])
    service = AccountService()
    service.delete_account(conn_ok, user_id, account_id)
    assert conn_ok.committed == 1

    conn_missing = FakeConnection(side_effects=[0])
    with pytest.raises(ResourceNotFoundError):
        service.delete_account(conn_missing, user_id, account_id)
    assert conn_missing.rolled_back == 1

    conn_conflict = FakeConnection(
        side_effects=[psycopg.errors.ForeignKeyViolation("fk_transactions_account")]
    )
    with pytest.raises(ConflictError) as exc_info:
        service.delete_account(conn_conflict, user_id, account_id)
    assert exc_info.value.status_code == 409
    assert conn_conflict.rolled_back == 1


def test_account_database_error_sanitized() -> None:
    conn = FakeConnection(
        side_effects=[psycopg.OperationalError("secret host 10.0.0.9 failed")]
    )
    service = AccountService()

    with pytest.raises(DatabaseOperationError) as exc_info:
        service.create_account(
            conn,
            uuid4(),
            AccountCreateRequest(name="Test", account_type=AccountType.CASH),
        )
    assert exc_info.value.status_code == 500
    assert "10.0.0.9" not in exc_info.value.detail
    assert conn.rolled_back == 1


def test_app_error_exception_handlers_serialize_consistently() -> None:
    test_app = FastAPI()
    register_exception_handlers(test_app)

    @test_app.get("/err/{kind}")
    def trigger(kind: str) -> None:
        mapping: dict[str, AppError] = {
            "400": BusinessValidationError("bad range"),
            "403": ForbiddenOperationError("forbidden"),
            "404": ResourceNotFoundError("not found"),
            "409": ConflictError("conflict"),
            "500": DatabaseOperationError(),
        }
        raise mapping[kind]

    with TestClient(test_app) as client:
        for code in ("400", "403", "404", "409", "500"):
            resp = client.get(f"/err/{code}")
            assert resp.status_code == int(code)
            assert set(resp.json().keys()) == {"detail"}
