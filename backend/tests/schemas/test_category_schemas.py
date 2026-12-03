from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.modules.categories.schema import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
)
from app.schemas.enums import CategoryTransactionType


def test_valid_category_creation_and_defaults() -> None:
    for tx_type in CategoryTransactionType:
        category = CategoryCreate(
            name="  Groceries  ",
            transaction_type=tx_type.value,
        )
        assert category.name == "Groceries"
        assert category.transaction_type is tx_type
        assert category.user_id is None
        assert category.is_system is False


def test_category_nullable_and_explicit_user_id() -> None:
    user_id = uuid4()
    user_category = CategoryCreate(
        user_id=user_id,
        name="Freelance",
        transaction_type="credit",
        is_system=False,
    )
    system_category = CategoryCreate(
        user_id=None,
        name="Utilities",
        transaction_type="debit",
        is_system=True,
    )
    assert user_category.user_id == user_id
    assert user_category.is_system is False
    assert system_category.user_id is None
    assert system_category.is_system is True


@pytest.mark.parametrize(
    "payload_override",
    [
        {},
        {"name": ""},
        {"name": "   "},
        {"name": "C" * 61},
    ],
)
def test_category_name_validation(payload_override: dict) -> None:
    payload = {"transaction_type": "debit", **payload_override}
    with pytest.raises(ValidationError):
        CategoryCreate(**payload)


def test_category_name_60_char_boundary() -> None:
    name_60 = "C" * 60
    category = CategoryCreate(name=name_60, transaction_type="both")
    assert category.name == name_60


def test_invalid_category_transaction_type() -> None:
    with pytest.raises(ValidationError):
        CategoryCreate(name="Transfer", transaction_type="transfer")


def test_category_create_rejects_database_generated_fields() -> None:
    with pytest.raises(ValidationError):
        CategoryCreate(
            id=uuid4(),
            name="Dining",
            transaction_type="debit",
        )
    with pytest.raises(ValidationError):
        CategoryCreate(
            name="Dining",
            transaction_type="debit",
            created_at=datetime.now(UTC),
        )


def test_category_partial_update_and_nullability() -> None:
    empty_update = CategoryUpdate()
    assert empty_update.model_fields_set == set()
    assert empty_update.model_dump(exclude_unset=True) == {}

    partial = CategoryUpdate(name="  Dining Out  ")
    assert partial.model_fields_set == {"name"}
    assert partial.model_dump(exclude_unset=True) == {"name": "Dining Out"}

    for field in ("name", "transaction_type"):
        with pytest.raises(ValidationError):
            CategoryUpdate(**{field: None})

    for immutable_field, value in (
        ("id", uuid4()),
        ("user_id", uuid4()),
        ("is_system", True),
        ("created_at", datetime.now(UTC)),
    ):
        with pytest.raises(ValidationError):
            CategoryUpdate(**{immutable_field: value})


def test_category_response_serialization_from_psycopg_dict() -> None:
    system_row = {
        "id": uuid4(),
        "user_id": None,
        "name": "Salary",
        "transaction_type": "credit",
        "is_system": True,
        "created_at": datetime.now(UTC),
    }
    system_response = CategoryResponse.model_validate(system_row)
    assert system_response.id == system_row["id"]
    assert system_response.user_id is None
    assert system_response.transaction_type is CategoryTransactionType.CREDIT
    assert system_response.is_system is True

    custom_user_id = uuid4()
    custom_row = {
        "id": uuid4(),
        "user_id": custom_user_id,
        "name": "Coffee",
        "transaction_type": "debit",
        "is_system": False,
        "created_at": datetime.now(UTC),
    }
    custom_response = CategoryResponse(**custom_row)
    assert custom_response.user_id == custom_user_id
    assert custom_response.is_system is False
