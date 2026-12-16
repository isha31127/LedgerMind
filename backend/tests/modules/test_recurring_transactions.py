from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.exceptions import BusinessValidationError
from app.modules.recurring_transactions.schema import (
    RecurringTransactionCreate,
)
from app.modules.recurring_transactions.service import (
    RecurringTransactionService,
)


@pytest.mark.parametrize(
    ("current_date", "frequency", "expected"),
    [
        (
            date(2026, 12, 1),
            "weekly",
            date(2026, 12, 8),
        ),
        (
            date(2026, 1, 15),
            "monthly",
            date(2026, 2, 15),
        ),
        (
            date(2026, 1, 31),
            "monthly",
            date(2026, 2, 28),
        ),
        (
            date(2026, 1, 31),
            "quarterly",
            date(2026, 4, 30),
        ),
        (
            date(2024, 2, 29),
            "yearly",
            date(2025, 2, 28),
        ),
    ],
)
def test_calculate_next_expected_date(
    current_date,
    frequency,
    expected,
):
    result = RecurringTransactionService.calculate_next_expected_date(
        current_date,
        frequency,
    )

    assert result == expected


def test_calculate_next_expected_date_rejects_unsupported_frequency():
    with pytest.raises(BusinessValidationError):
        RecurringTransactionService.calculate_next_expected_date(
            date(2026, 1, 1),
            "daily",
        )


def test_create_schema_accepts_quarterly_frequency():
    payload = RecurringTransactionCreate(
        amount=Decimal("500.00"),
        frequency="quarterly",
        start_date=date(2026, 1, 1),
    )

    assert payload.frequency == "quarterly"


def test_create_schema_rejects_daily_frequency():
    with pytest.raises(ValidationError):
        RecurringTransactionCreate(
            amount=Decimal("500.00"),
            frequency="daily",
            start_date=date(2026, 1, 1),
        )