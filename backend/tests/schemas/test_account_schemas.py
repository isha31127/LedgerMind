from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.accounts.schema import AccountCreate, AccountResponse, AccountUpdate
from app.schemas.enums import AccountType


def test_valid_account_creation_with_all_fields() -> None:
    user_id = uuid4()
    for account_type in AccountType:
        account = AccountCreate(
            user_id=user_id,
            name="  Primary Checking  ",
            account_type=account_type.value,
            balance=Decimal("12500.75"),
            currency="usd",
        )
        assert account.user_id == user_id
        assert account.name == "Primary Checking"
        assert account.account_type is account_type
        assert account.balance == Decimal("12500.75")
        assert account.currency == "USD"


def test_account_creation_defaults() -> None:
    account = AccountCreate(
        user_id=uuid4(),
        name="Wallet",
        account_type=AccountType.CASH,
    )
    assert account.balance == Decimal("0.00")
    assert account.currency == "INR"


@pytest.mark.parametrize(
    "payload_override",
    [
        {},
        {"name": ""},
        {"name": "   "},
        {"name": "A" * 101},
    ],
)
def test_account_name_validation(payload_override: dict) -> None:
    payload = {
        "user_id": uuid4(),
        "account_type": "bank",
        **payload_override,
    }
    with pytest.raises(ValidationError):
        AccountCreate(**payload)


def test_invalid_account_type() -> None:
    with pytest.raises(ValidationError):
        AccountCreate(
            user_id=uuid4(),
            name="Savings",
            account_type="savings",
        )


@pytest.mark.parametrize("bad_currency", ["", "IN", "USDD", "123", "IN1", "   ", "IN "])
def test_invalid_currency_length_and_format(bad_currency: str) -> None:
    with pytest.raises(ValidationError):
        AccountCreate(
            user_id=uuid4(),
            name="Savings",
            account_type="bank",
            currency=bad_currency,
        )


@pytest.mark.parametrize(
    "bad_balance",
    [
        "12.345",
        12.345,
        Decimal("0.001"),
        Decimal("10000000000000.00"),
        Decimal("-10000000000000.00"),
        Decimal("NaN"),
        Decimal("Infinity"),
        True,
    ],
)
def test_invalid_account_balance_precision_and_bounds(bad_balance: object) -> None:
    with pytest.raises(ValidationError):
        AccountCreate(
            user_id=uuid4(),
            name="Savings",
            account_type="bank",
            balance=bad_balance,
        )


def test_account_balance_numeric_15_2_boundaries() -> None:
    max_account = AccountCreate(
        user_id=uuid4(),
        name="Max Balance",
        account_type="bank",
        balance=Decimal("9999999999999.99"),
    )
    negative_account = AccountCreate(
        user_id=uuid4(),
        name="Credit Card",
        account_type="credit_card",
        balance=Decimal("-9999999999999.99"),
    )
    assert max_account.balance == Decimal("9999999999999.99")
    assert negative_account.balance == Decimal("-9999999999999.99")


def test_account_create_rejects_database_generated_fields() -> None:
    with pytest.raises(ValidationError):
        AccountCreate(
            id=uuid4(),
            user_id=uuid4(),
            name="Savings",
            account_type="bank",
        )
    with pytest.raises(ValidationError):
        AccountCreate(
            user_id=uuid4(),
            name="Savings",
            account_type="bank",
            created_at=datetime.now(UTC),
        )


def test_account_partial_update_and_nullability() -> None:
    empty_update = AccountUpdate()
    assert empty_update.model_fields_set == set()
    assert empty_update.model_dump(exclude_unset=True) == {}

    partial = AccountUpdate(name="  Updated Bank  ", balance=Decimal("500.50"))
    assert partial.model_fields_set == {"name", "balance"}
    assert partial.model_dump(exclude_unset=True) == {
        "name": "Updated Bank",
        "balance": Decimal("500.50"),
    }

    for field in ("name", "account_type", "balance", "currency"):
        with pytest.raises(ValidationError):
            AccountUpdate(**{field: None})

    for immutable_field, value in (
        ("id", uuid4()),
        ("user_id", uuid4()),
        ("created_at", datetime.now(UTC)),
    ):
        with pytest.raises(ValidationError):
            AccountUpdate(**{immutable_field: value})


def test_account_response_serialization_from_psycopg_dict() -> None:
    row = {
        "id": uuid4(),
        "user_id": uuid4(),
        "name": "HDFC Bank",
        "account_type": "bank",
        "balance": Decimal("45200.25"),
        "currency": "INR",
        "created_at": datetime.now(UTC),
    }
    response = AccountResponse.model_validate(row)
    assert response.id == row["id"]
    assert response.user_id == row["user_id"]
    assert response.name == "HDFC Bank"
    assert response.account_type is AccountType.BANK
    assert response.balance == Decimal("45200.25")
    assert response.currency == "INR"
    assert response.created_at == row["created_at"]
