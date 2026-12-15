from datetime import UTC, datetime
import os
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
import psycopg
import pytest

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from app.core.exceptions import (
    BusinessValidationError,
    ConflictError,
    ForbiddenOperationError,
    ResourceNotFoundError,
    register_exception_handlers,
)
from app.core.security import create_access_token
from app.db.connection import get_db_connection
from app.db.migration_runner import get_migration_files
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.router import router as categories_router
from app.modules.categories.schema import CategoryUpdate
from app.modules.categories.service import CategoryService
from app.schemas.enums import CategoryTransactionType
from app.schemas.pagination import PaginationParams
from tests.modules.conftest import FakeConnection


def _category_row(
    *,
    user_id=None,
    category_id=None,
    name="Groceries",
    transaction_type="debit",
    is_system=False,
) -> dict:
    return {
        "id": category_id or uuid4(),
        "user_id": user_id,
        "name": name,
        "transaction_type": transaction_type,
        "is_system": is_system,
        "created_at": datetime.now(UTC),
    }


def test_create_custom_category_and_duplicate_conflict() -> None:
    user_id = uuid4()
    created = _category_row(user_id=user_id, name="Snacks", is_system=False)
    conn = FakeConnection(side_effects=[None, created])
    service = CategoryService()

    result = service.create_category(
        conn,
        user_id,
        CategoryCreateRequest(
            name="Snacks",
            transaction_type=CategoryTransactionType.DEBIT,
        ),
    )
    assert result.user_id == user_id
    assert result.is_system is False
    assert conn.committed == 1

    conn_dup = FakeConnection(side_effects=[{"id": uuid4()}])
    with pytest.raises(ConflictError) as exc_info:
        service.create_category(
            conn_dup,
            user_id,
            CategoryCreateRequest(name="snacks", transaction_type="debit"),
        )
    assert exc_info.value.status_code == 409
    assert conn_dup.rolled_back == 1


def test_list_and_get_categories_include_system_and_user_owned() -> None:
    user_id = uuid4()
    system_cat = _category_row(user_id=None, name="Utilities", is_system=True)
    custom_cat = _category_row(user_id=user_id, name="Coffee", is_system=False)
    conn = FakeConnection(side_effects=[{"total": 2}, [system_cat, custom_cat]])
    service = CategoryService()

    page = service.list_categories(conn, user_id, PaginationParams())
    assert page.total == 2
    assert page.items[0].is_system is True
    assert page.items[1].user_id == user_id

    conn_get = FakeConnection(side_effects=[system_cat, None])
    assert service.get_category(conn_get, user_id, system_cat["id"]).is_system is True
    with pytest.raises(ResourceNotFoundError):
        service.get_category(conn_get, user_id, uuid4())


def test_update_category_ownership_and_system_category_protection() -> None:
    user_id = uuid4()
    other_user = uuid4()
    system_cat = _category_row(user_id=None, is_system=True)
    other_cat = _category_row(user_id=other_user, is_system=False)
    own_cat = _category_row(user_id=user_id, name="Old", is_system=False)
    updated_cat = {**own_cat, "name": "New"}

    service = CategoryService()

    conn_sys = FakeConnection(side_effects=[system_cat])
    with pytest.raises(ForbiddenOperationError) as exc_sys:
        service.update_category(conn_sys, user_id, system_cat["id"], CategoryUpdate(name="X"))
    assert exc_sys.value.status_code == 403

    conn_other = FakeConnection(side_effects=[other_cat])
    with pytest.raises(ResourceNotFoundError):
        service.update_category(conn_other, user_id, other_cat["id"], CategoryUpdate(name="X"))

    conn_ok = FakeConnection(side_effects=[own_cat, None, updated_cat])
    res = service.update_category(conn_ok, user_id, own_cat["id"], CategoryUpdate(name="New"))
    assert res.name == "New"
    assert conn_ok.committed == 1


def test_delete_category_system_protection_and_fk_conflict() -> None:
    user_id = uuid4()
    system_cat = _category_row(user_id=None, is_system=True)
    own_cat = _category_row(user_id=user_id, is_system=False)
    service = CategoryService()

    conn_sys = FakeConnection(side_effects=[system_cat])
    with pytest.raises(ForbiddenOperationError):
        service.delete_category(conn_sys, user_id, system_cat["id"])

    conn_ref = FakeConnection(
        side_effects=[own_cat, psycopg.errors.ForeignKeyViolation("fk_tx_cat")]
    )
    with pytest.raises(ConflictError) as exc_ref:
        service.delete_category(conn_ref, user_id, own_cat["id"])
    assert exc_ref.value.status_code == 409
    assert conn_ref.rolled_back == 1

    conn_ok = FakeConnection(side_effects=[own_cat, 1])
    service.delete_category(conn_ok, user_id, own_cat["id"])
    assert conn_ok.committed == 1


def test_list_categories_filters_by_transaction_type() -> None:
    user_id = uuid4()
    salary = _category_row(
        user_id=None,
        name="Salary",
        transaction_type="credit",
        is_system=True,
    )
    conn = FakeConnection(side_effects=[{"total": 1}, [salary]])
    service = CategoryService()

    page = service.list_categories(
        conn,
        user_id,
        PaginationParams(),
        transaction_type=CategoryTransactionType.CREDIT,
    )
    assert page.total == 1
    assert page.items[0].transaction_type is CategoryTransactionType.CREDIT
    assert conn.executed[-1].params == (user_id, "credit", 20, 0)


def test_update_category_blocks_narrowing_type_when_in_use_but_allows_both() -> None:
    user_id = uuid4()
    own_cat = _category_row(
        user_id=user_id,
        name="Freelance",
        transaction_type="debit",
        is_system=False,
    )
    service = CategoryService()

    conn_blocked = FakeConnection(side_effects=[own_cat, {"referenced": True}])
    with pytest.raises(ConflictError) as exc_info:
        service.update_category(
            conn_blocked,
            user_id,
            own_cat["id"],
            CategoryUpdate(transaction_type=CategoryTransactionType.CREDIT),
        )
    assert exc_info.value.status_code == 409
    assert conn_blocked.rolled_back == 1

    updated_both = {**own_cat, "transaction_type": "both"}
    conn_both = FakeConnection(side_effects=[own_cat, updated_both])
    res = service.update_category(
        conn_both,
        user_id,
        own_cat["id"],
        CategoryUpdate(transaction_type=CategoryTransactionType.BOTH),
    )
    assert res.transaction_type is CategoryTransactionType.BOTH
    assert conn_both.committed == 1


def test_delete_category_with_safe_reassignment_and_validation() -> None:
    user_id = uuid4()
    source = _category_row(
        user_id=user_id,
        name="Dining Out",
        transaction_type="debit",
        is_system=False,
    )
    target_sys = _category_row(
        user_id=None,
        name="Food and Dining",
        transaction_type="debit",
        is_system=True,
    )
    income_target = _category_row(
        user_id=None,
        name="Salary",
        transaction_type="credit",
        is_system=True,
    )
    service = CategoryService()

    # Self-reassignment rejected (400).
    conn_self = FakeConnection(side_effects=[source])
    with pytest.raises(BusinessValidationError):
        service.delete_category(conn_self, user_id, source["id"], reassign_to=source["id"])
    assert conn_self.rolled_back == 1

    # Missing/unowned replacement rejected (404).
    conn_missing = FakeConnection(side_effects=[source, None])
    with pytest.raises(ResourceNotFoundError):
        service.delete_category(conn_missing, user_id, source["id"], reassign_to=uuid4())
    assert conn_missing.rolled_back == 1

    # Incompatible transaction_type rejected (400).
    conn_type = FakeConnection(side_effects=[source, income_target])
    with pytest.raises(BusinessValidationError):
        service.delete_category(
            conn_type, user_id, source["id"], reassign_to=income_target["id"]
        )
    assert conn_type.rolled_back == 1

    # Budget conflict rejected (409).
    conn_budget = FakeConnection(side_effects=[source, target_sys, {"id": uuid4()}])
    with pytest.raises(ConflictError):
        service.delete_category(
            conn_budget, user_id, source["id"], reassign_to=target_sys["id"]
        )
    assert conn_budget.rolled_back == 1

    # Happy path: checks ownership, target, no budget conflict, reassigns tx/recurring/budgets, deletes, commits.
    conn_ok = FakeConnection(
        side_effects=[source, target_sys, None, None, None, None, 1]
    )
    service.delete_category(conn_ok, user_id, source["id"], reassign_to=target_sys["id"])
    assert conn_ok.committed == 1
    assert conn_ok.rolled_back == 0
    executed_sql = [str(q.query) for q in conn_ok.executed]
    assert any("UPDATE transactions" in sql_text for sql_text in executed_sql)
    assert any("UPDATE recurring_transactions" in sql_text for sql_text in executed_sql)
    assert any("UPDATE budgets" in sql_text for sql_text in executed_sql)


def test_categories_http_routes_filtering_and_reassign_delete() -> None:
    user = {
        "id": uuid4(),
        "full_name": "Suhani Sagar",
        "email": "suhani@example.com",
        "created_at": datetime.now(UTC),
    }
    user_id = user["id"]
    token = create_access_token(user_id)
    headers = {"Authorization": f"Bearer {token}"}
    salary = _category_row(
        user_id=None, name="Salary", transaction_type="credit", is_system=True
    )
    source = _category_row(
        user_id=user_id, name="Snacks", transaction_type="debit", is_system=False
    )
    target = _category_row(
        user_id=None, name="Groceries", transaction_type="debit", is_system=True
    )

    conn = FakeConnection(
        side_effects=[
            # 1. GET /api/v1/categories?transaction_type=credit -> 200
            user,
            {"total": 1},
            [salary],
            # 2. DELETE /api/v1/categories/{id}?reassign_to={target_id} -> 204
            user,
            source,
            target,
            None,
            None,
            None,
            None,
            1,
        ]
    )

    test_app = FastAPI()
    register_exception_handlers(test_app)
    test_app.include_router(categories_router, prefix="/api/v1")

    def _override_db():
        yield conn

    test_app.dependency_overrides[get_db_connection] = _override_db
    try:
        with TestClient(test_app) as client:
            r_list = client.get(
                "/api/v1/categories?transaction_type=credit",
                headers=headers,
            )
            assert r_list.status_code == 200
            assert r_list.json()["total"] == 1
            assert r_list.json()["items"][0]["transaction_type"] == "credit"

            r_del = client.delete(
                f"/api/v1/categories/{source['id']}?reassign_to={target['id']}",
                headers=headers,
            )
            assert r_del.status_code == 204
            assert conn.committed == 1
    finally:
        test_app.dependency_overrides.clear()


def test_seed_system_categories_migration_valid_and_discoverable() -> None:
    migrations = dict(get_migration_files())
    assert "003" in migrations
    sql_text = migrations["003"].read_text(encoding="utf-8")
    assert "'credit'" in sql_text
    assert "'debit'" in sql_text
    assert "'both'" in sql_text
    assert "is_system" in sql_text
    assert "WHERE NOT EXISTS" in sql_text
