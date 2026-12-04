from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest

from app.core.exceptions import (
    BusinessValidationError,
    DatabaseOperationError,
    ResourceNotFoundError,
)
from app.modules.transactions.request_schema import (
    TransactionCreateRequest,
    TransactionFilterParams,
)
from app.modules.transactions.schema import TransactionUpdate
from app.modules.transactions.service import TransactionService
from app.schemas.enums import TransactionSource, TransactionType
from app.schemas.pagination import PaginationParams
from tests.modules.conftest import FakeConnection


def _tx_row(*, user_id=None, account_id=None, category_id=None, tx_id=None, amount=Decimal("250.00")) -> dict:
    return {
        "id": tx_id or uuid4(),
        "user_id": user_id or uuid4(),
        "account_id": account_id or uuid4(),
        "statement_id": None,
        "category_id": category_id,
        "amount": amount,
        "transaction_type": "debit",
        "merchant": "Coffee Shop",
        "description": "Morning coffee",
        "transaction_date": datetime.now(UTC),
        "source": "manual",
        "created_at": datetime.now(UTC),
    }


def test_create_transaction_validates_references_and_commits() -> None:
    user_id = uuid4()
    account_id = uuid4()
    category_id = uuid4()
    account_row = {"id": account_id, "user_id": user_id}
    category_row = {"id": category_id, "user_id": None, "is_system": True}
    tx_row = _tx_row(user_id=user_id, account_id=account_id, category_id=category_id)

    conn = FakeConnection(side_effects=[account_row, category_row, tx_row])
    service = TransactionService()

    res = service.create_transaction(
        conn,
        user_id,
        TransactionCreateRequest(
            account_id=account_id,
            category_id=category_id,
            amount=Decimal("250.00"),
            transaction_type=TransactionType.DEBIT,
            merchant="Coffee Shop",
            description="Morning coffee",
            transaction_date=tx_row["transaction_date"],
            source=TransactionSource.MANUAL,
        ),
    )

    assert res.user_id == user_id
    assert res.account_id == account_id
    assert res.category_id == category_id
    assert conn.committed == 1


def test_create_transaction_rejects_unowned_account_or_inaccessible_category() -> None:
    user_id = uuid4()
    account_id = uuid4()
    category_id = uuid4()
    service = TransactionService()

    conn_no_acc = FakeConnection(side_effects=[None])
    with pytest.raises(ResourceNotFoundError):
        service.create_transaction(
            conn_no_acc,
            user_id,
            TransactionCreateRequest(
                account_id=account_id,
                amount=Decimal("10.00"),
                transaction_type="debit",
                transaction_date=datetime.now(UTC),
                source="manual",
            ),
        )
    assert conn_no_acc.rolled_back == 1

    conn_no_cat = FakeConnection(side_effects=[{"id": account_id}, None])
    with pytest.raises(ResourceNotFoundError):
        service.create_transaction(
            conn_no_cat,
            user_id,
            TransactionCreateRequest(
                account_id=account_id,
                category_id=category_id,
                amount=Decimal("10.00"),
                transaction_type="debit",
                transaction_date=datetime.now(UTC),
                source="manual",
            ),
        )
    assert conn_no_cat.rolled_back == 1


def test_list_transactions_with_filters_pagination_and_invalid_dates() -> None:
    user_id = uuid4()
    account_id = uuid4()
    category_id = uuid4()
    now = datetime.now(UTC)
    start = now - timedelta(days=7)

    tx = _tx_row(user_id=user_id, account_id=account_id, category_id=category_id)
    conn = FakeConnection(side_effects=[{"total": 1}, [tx]])
    service = TransactionService()

    filters = TransactionFilterParams(
        account_id=account_id,
        category_id=category_id,
        transaction_type=TransactionType.DEBIT,
        start_date=start,
        end_date=now,
    )
    page = service.list_transactions(conn, user_id, filters, PaginationParams(page=1, page_size=10))

    assert page.total == 1
    assert len(page.items) == 1
    assert conn.executed[1].params == (
        user_id,
        account_id,
        category_id,
        "debit",
        start,
        now,
        10,
        0,
    )

    bad_filters = TransactionFilterParams(start_date=now, end_date=start)
    with pytest.raises(BusinessValidationError):
        service.list_transactions(conn, user_id, bad_filters, PaginationParams())


def test_get_update_delete_transaction_ownership_and_nullable_clearing() -> None:
    user_id = uuid4()
    tx_id = uuid4()
    existing = _tx_row(user_id=user_id, tx_id=tx_id, category_id=uuid4())
    cleared = {**existing, "category_id": None, "merchant": None, "amount": Decimal("99.50")}
    service = TransactionService()

    conn_missing = FakeConnection(side_effects=[None])
    with pytest.raises(ResourceNotFoundError):
        service.get_transaction(conn_missing, user_id, tx_id)

    conn_upd = FakeConnection(side_effects=[existing, cleared])
    upd = service.update_transaction(
        conn_upd,
        user_id,
        tx_id,
        TransactionUpdate(category_id=None, merchant=None, amount=Decimal("99.50")),
    )
    assert upd.category_id is None
    assert upd.merchant is None
    assert upd.amount == Decimal("99.50")
    assert conn_upd.committed == 1

    conn_del = FakeConnection(side_effects=[1])
    service.delete_transaction(conn_del, user_id, tx_id)
    assert conn_del.committed == 1

    conn_err = FakeConnection(side_effects=[psycopg.OperationalError("internal")])
    with pytest.raises(DatabaseOperationError):
        service.delete_transaction(conn_err, user_id, tx_id)
    assert conn_err.rolled_back == 1
