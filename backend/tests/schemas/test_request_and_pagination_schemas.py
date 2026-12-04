from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.exceptions import BusinessValidationError
from app.modules.accounts.request_schema import AccountCreateRequest
from app.modules.accounts.schema import AccountCreate
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.schema import CategoryCreate
from app.modules.transactions.request_schema import (
    TransactionCreateRequest,
    TransactionFilterParams,
)
from app.modules.transactions.schema import TransactionCreate
from app.schemas.enums import AccountType, CategoryTransactionType, TransactionSource, TransactionType
from app.schemas.pagination import PaginatedResponse, PaginationParams


def test_account_create_request_rejects_client_user_id_and_maps_to_create() -> None:
    req = AccountCreateRequest(
        name="  Salary Account  ",
        account_type=AccountType.BANK,
    )
    assert req.balance == Decimal("0.00")
    assert req.currency == "INR"

    user_id = uuid4()
    internal = req.to_create_schema(user_id)
    assert isinstance(internal, AccountCreate)
    assert internal.user_id == user_id
    assert internal.name == "Salary Account"

    for forbidden in ("user_id", "id", "created_at"):
        with pytest.raises(ValidationError):
            AccountCreateRequest(
                name="Savings",
                account_type="bank",
                **{forbidden: uuid4() if forbidden != "created_at" else datetime.now(UTC)},
            )


def test_category_create_request_rejects_user_id_and_is_system() -> None:
    req = CategoryCreateRequest(
        name="  Dining  ",
        transaction_type=CategoryTransactionType.DEBIT,
    )
    user_id = uuid4()
    internal = req.to_create_schema(user_id)
    assert isinstance(internal, CategoryCreate)
    assert internal.user_id == user_id
    assert internal.is_system is False
    assert internal.name == "Dining"

    with pytest.raises(ValidationError):
        CategoryCreateRequest(
            name="Dining",
            transaction_type="debit",
            user_id=user_id,
        )
    with pytest.raises(ValidationError):
        CategoryCreateRequest(
            name="System Override",
            transaction_type="debit",
            is_system=True,
        )


def test_transaction_create_request_rejects_user_id_and_maps_to_create() -> None:
    account_id = uuid4()
    now = datetime.now(UTC)
    req = TransactionCreateRequest(
        account_id=account_id,
        amount=Decimal("125.50"),
        transaction_type=TransactionType.DEBIT,
        transaction_date=now,
        source=TransactionSource.MANUAL,
    )
    user_id = uuid4()
    internal = req.to_create_schema(user_id)
    assert isinstance(internal, TransactionCreate)
    assert internal.user_id == user_id
    assert internal.account_id == account_id
    assert internal.amount == Decimal("125.50")

    with pytest.raises(ValidationError):
        TransactionCreateRequest(
            user_id=user_id,
            account_id=account_id,
            amount=Decimal("10.00"),
            transaction_type="debit",
            transaction_date=now,
            source="manual",
        )


def test_transaction_filter_params_date_range() -> None:
    now = datetime.now(UTC)
    valid = TransactionFilterParams(
        start_date=now - timedelta(days=1),
        end_date=now,
    )
    valid.validate_date_range()

    invalid = TransactionFilterParams(
        start_date=now,
        end_date=now - timedelta(days=1),
    )
    with pytest.raises(BusinessValidationError) as exc_info:
        invalid.validate_date_range()
    assert exc_info.value.status_code == 400


def test_pagination_params_and_paginated_response() -> None:
    defaults = PaginationParams()
    assert defaults.page == 1
    assert defaults.page_size == 20
    assert defaults.offset == 0
    assert defaults.limit == 20

    page_two = PaginationParams(page=3, page_size=25)
    assert page_two.offset == 50
    assert page_two.limit == 25

    with pytest.raises(ValidationError):
        PaginationParams(page=0)
    with pytest.raises(ValidationError):
        PaginationParams(page_size=0)
    with pytest.raises(ValidationError):
        PaginationParams(page_size=101)

    empty = PaginatedResponse[str].create(items=[], total=0, page=1, page_size=20)
    assert empty.total_pages == 0

    populated = PaginatedResponse[str].create(
        items=["a", "b"], total=45, page=1, page_size=20
    )
    assert populated.total_pages == 3
