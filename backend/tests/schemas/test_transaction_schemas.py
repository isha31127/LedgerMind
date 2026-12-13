from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.transactions.request_schema import TransactionFilterParams
from app.modules.transactions.schema import (
    TransactionCreate,
    TransactionResponse,
    TransactionUpdate,
)
from app.schemas.enums import TransactionSource, TransactionType


def _base_transaction_payload() -> dict:
    return {
        "user_id": uuid4(),
        "account_id": uuid4(),
        "amount": Decimal("250.75"),
        "transaction_type": TransactionType.DEBIT,
        "transaction_date": datetime.now(UTC),
        "source": TransactionSource.MANUAL,
    }


def test_valid_transaction_creation_and_all_enums() -> None:
    statement_id = uuid4()
    category_id = uuid4()
    for tx_type in TransactionType:
        for source in TransactionSource:
            payload = {
                **_base_transaction_payload(),
                "statement_id": statement_id,
                "category_id": category_id,
                "transaction_type": tx_type.value,
                "merchant": "  Acme Store  ",
                "description": "Monthly groceries",
                "source": source.value,
            }
            tx = TransactionCreate(**payload)
            assert tx.statement_id == statement_id
            assert tx.category_id == category_id
            assert tx.transaction_type is tx_type
            assert tx.source is source
            assert tx.merchant == "Acme Store"
            assert tx.description == "Monthly groceries"


def test_nullable_statement_id_and_category_id() -> None:
    omitted = TransactionCreate(**_base_transaction_payload())
    assert omitted.statement_id is None
    assert omitted.category_id is None
    assert omitted.merchant is None
    assert omitted.description is None

    explicit_nulls = TransactionCreate(
        **_base_transaction_payload(),
        statement_id=None,
        category_id=None,
        merchant=None,
        description=None,
    )
    assert explicit_nulls.statement_id is None
    assert explicit_nulls.category_id is None


@pytest.mark.parametrize(
    "bad_amount",
    [
        0,
        "0",
        "0.00",
        Decimal(0),
        Decimal("-0.01"),
        -100,
        "-50.25",
    ],
)
def test_transaction_rejects_zero_and_negative_amounts(bad_amount: object) -> None:
    payload = {**_base_transaction_payload(), "amount": bad_amount}
    with pytest.raises(ValidationError):
        TransactionCreate(**payload)


@pytest.mark.parametrize(
    "bad_amount",
    [
        "10.123",
        10.123,
        Decimal("0.001"),
        Decimal("9999999999999.999"),
        Decimal(10000000000000),
        Decimal("10000000000000.00"),
        Decimal("NaN"),
        Decimal("Infinity"),
        True,
    ],
)
def test_transaction_rejects_excessive_precision_and_overflow(
    bad_amount: object,
) -> None:
    payload = {**_base_transaction_payload(), "amount": bad_amount}
    with pytest.raises(ValidationError):
        TransactionCreate(**payload)


def test_transaction_numeric_15_2_maximum_and_minimum_boundaries() -> None:
    max_tx = TransactionCreate(
        **{**_base_transaction_payload(), "amount": Decimal("9999999999999.99")}
    )
    min_tx = TransactionCreate(
        **{**_base_transaction_payload(), "amount": Decimal("0.01")}
    )
    assert max_tx.amount == Decimal("9999999999999.99")
    assert min_tx.amount == Decimal("0.01")


@pytest.mark.parametrize("bad_type", ["both", "refund", ""])
def test_invalid_transaction_type(bad_type: str) -> None:
    payload = {**_base_transaction_payload(), "transaction_type": bad_type}
    with pytest.raises(ValidationError):
        TransactionCreate(**payload)


@pytest.mark.parametrize("bad_source", ["csv", "xlsx", "manual_entry", "bank", ""])
def test_invalid_transaction_source(bad_source: str) -> None:
    payload = {**_base_transaction_payload(), "source": bad_source}
    with pytest.raises(ValidationError):
        TransactionCreate(**payload)


@pytest.mark.parametrize("uuid_field", ["user_id", "account_id", "statement_id", "category_id"])
def test_invalid_uuid_rejected(uuid_field: str) -> None:
    payload = {**_base_transaction_payload(), uuid_field: "not-a-valid-uuid"}
    with pytest.raises(ValidationError):
        TransactionCreate(**payload)


@pytest.mark.parametrize("bad_date", ["not-a-date", "2026-13-45", ""])
def test_invalid_transaction_datetime(bad_date: str) -> None:
    payload = {**_base_transaction_payload(), "transaction_date": bad_date}
    with pytest.raises(ValidationError):
        TransactionCreate(**payload)


@pytest.mark.parametrize(
    "missing_field",
    [
        "user_id",
        "account_id",
        "amount",
        "transaction_type",
        "transaction_date",
        "source",
    ],
)
def test_missing_required_transaction_fields(missing_field: str) -> None:
    payload = _base_transaction_payload()
    del payload[missing_field]
    with pytest.raises(ValidationError):
        TransactionCreate(**payload)


def test_transaction_merchant_max_length() -> None:
    ok_tx = TransactionCreate(**{**_base_transaction_payload(), "merchant": "M" * 255})
    assert ok_tx.merchant == "M" * 255

    with pytest.raises(ValidationError):
        TransactionCreate(**{**_base_transaction_payload(), "merchant": "M" * 256})


def test_transaction_create_rejects_database_generated_fields() -> None:
    with pytest.raises(ValidationError):
        TransactionCreate(**{**_base_transaction_payload(), "id": uuid4()})
    with pytest.raises(ValidationError):
        TransactionCreate(
            **{**_base_transaction_payload(), "created_at": datetime.now(UTC)}
        )


def test_transaction_partial_update_omitted_vs_explicit_null() -> None:
    omitted_update = TransactionUpdate(amount=Decimal("42.50"))
    assert omitted_update.model_fields_set == {"amount"}
    assert omitted_update.model_dump(exclude_unset=True) == {
        "amount": Decimal("42.50")
    }
    assert "category_id" not in omitted_update.model_fields_set

    explicit_null_update = TransactionUpdate(
        statement_id=None,
        category_id=None,
        merchant=None,
        description=None,
    )
    assert explicit_null_update.model_fields_set == {
        "statement_id",
        "category_id",
        "merchant",
        "description",
    }
    assert explicit_null_update.model_dump(exclude_unset=True) == {
        "statement_id": None,
        "category_id": None,
        "merchant": None,
        "description": None,
    }

    for non_nullable_field in (
        "account_id",
        "amount",
        "transaction_type",
        "transaction_date",
        "source",
    ):
        with pytest.raises(ValidationError):
            TransactionUpdate(**{non_nullable_field: None})

    for immutable_field, value in (
        ("id", uuid4()),
        ("user_id", uuid4()),
        ("created_at", datetime.now(UTC)),
    ):
        with pytest.raises(ValidationError):
            TransactionUpdate(**{immutable_field: value})


def test_transaction_response_serialization_from_psycopg_dict() -> None:
    row = {
        "id": uuid4(),
        "user_id": uuid4(),
        "account_id": uuid4(),
        "statement_id": None,
        "category_id": uuid4(),
        "amount": Decimal("1999.99"),
        "transaction_type": "credit",
        "merchant": "Employer Inc",
        "description": "Reimbursement",
        "transaction_date": datetime.now(UTC),
        "source": "API",
        "created_at": datetime.now(UTC),
    }
    response = TransactionResponse.model_validate(row)
    assert response.id == row["id"]
    assert response.user_id == row["user_id"]
    assert response.account_id == row["account_id"]
    assert response.statement_id is None
    assert response.category_id == row["category_id"]
    assert response.amount == Decimal("1999.99")
    assert response.transaction_type is TransactionType.CREDIT
    assert response.source is TransactionSource.API
    assert response.created_at == row["created_at"]

@pytest.mark.parametrize(
    ("input_date", "expected_date"),
    [
        (
            "2026-12-14T10:30:00Z",
            datetime(2026, 12, 14, 10, 30, tzinfo=UTC),
        ),
        (
            "2026-12-14T16:00:00+05:30",
            datetime(2026, 12, 14, 10, 30, tzinfo=UTC),
        ),
    ],
)
def test_transaction_date_normalized_to_utc(
    input_date: str,
    expected_date: datetime,
) -> None:
    payload = {
        **_base_transaction_payload(),
        "transaction_date": input_date,
    }

    tx = TransactionCreate(**payload)

    assert tx.transaction_date == expected_date
    assert tx.transaction_date.tzinfo == UTC


def test_transaction_rejects_naive_datetime() -> None:
    payload = {
        **_base_transaction_payload(),
        "transaction_date": "2026-12-14T10:30:00",
    }

    with pytest.raises(ValidationError):
        TransactionCreate(**payload)


def test_transaction_update_normalizes_datetime_to_utc() -> None:
    update = TransactionUpdate(
        transaction_date="2026-12-14T16:00:00+05:30"
    )

    assert update.transaction_date == datetime(
        2026, 12, 14, 10, 30, tzinfo=UTC
    )


def test_transaction_update_rejects_naive_datetime() -> None:
    with pytest.raises(ValidationError):
        TransactionUpdate(transaction_date="2026-12-14T10:30:00")


def test_transaction_filter_dates_normalized_to_utc() -> None:
    filters = TransactionFilterParams(
        start_date="2026-12-14T16:00:00+05:30",
        end_date="2026-12-15T10:00:00Z",
    )

    assert filters.start_date == datetime(
        2026, 12, 14, 10, 30, tzinfo=UTC
    )
    assert filters.end_date == datetime(
        2026, 12, 15, 10, 0, tzinfo=UTC
    )


@pytest.mark.parametrize("field", ["start_date", "end_date"])
def test_transaction_filter_rejects_naive_datetime(field: str) -> None:
    with pytest.raises(ValidationError):
        TransactionFilterParams(**{field: "2026-12-14T10:30:00"})

def test_transaction_update_normalizes_datetime_to_utc() -> None:
    update = TransactionUpdate(
        transaction_date="2026-12-14T16:00:00+05:30"
    )
    assert update.transaction_date == datetime(2026, 12, 14, 10, 30, tzinfo=UTC)


def test_transaction_update_rejects_naive_datetime() -> None:
    with pytest.raises(ValidationError):
        TransactionUpdate(transaction_date="2026-12-14T10:30:00")
