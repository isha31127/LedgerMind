from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest

from app.core.exceptions import (
    ConflictError,
    ForbiddenOperationError,
    ResourceNotFoundError,
)
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.schema import CategoryUpdate
from app.modules.categories.service import CategoryService
from app.schemas.enums import CategoryTransactionType
from app.schemas.pagination import PaginationParams
from tests.modules.conftest import FakeConnection


def _category_row(*, user_id=None, category_id=None, name="Groceries", is_system=False) -> dict:
    return {
        "id": category_id or uuid4(),
        "user_id": user_id,
        "name": name,
        "transaction_type": "debit",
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
