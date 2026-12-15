from datetime import date
from decimal import Decimal

import pytest

from app.modules.statements.parser.normalizer import (
    normalize_transactions,
    parse_money,
    parse_transaction_date,
)
from app.modules.statements.parser.schemas import RawTransactionRow
from app.schemas.enums import StatementFileType, TransactionType


def make_row(**kwargs):
    defaults = {
        "row_number": 1,
        "transaction_date": "2026-01-15",
        "description": "Test transaction",
        "debit": "500.00",
        "credit": None,
        "balance": None,
    }
    defaults.update(kwargs)
    return RawTransactionRow(**defaults)


def test_normalizes_debit_transaction():
    result = normalize_transactions(
        [make_row()],
        StatementFileType.CSV,
    )

    assert result.successful_rows == 1
    assert result.failed_rows == 0
    assert result.transactions[0].amount == Decimal("500.00")
    assert result.transactions[0].transaction_type == TransactionType.DEBIT


def test_normalizes_credit_transaction():
    result = normalize_transactions(
        [make_row(debit=None, credit="2500")],
        StatementFileType.CSV,
    )

    transaction = result.transactions[0]

    assert transaction.amount == Decimal("2500")
    assert transaction.transaction_type == TransactionType.CREDIT

def test_normalizes_single_amount_and_type():
    result = normalize_transactions(
        [
            make_row(
                debit=None,
                amount="1500.50",
                transaction_type="CR",
            )
        ],
        StatementFileType.XLSX,
    )

    transaction = result.transactions[0]

    assert transaction.amount == Decimal("1500.50")
    assert transaction.transaction_type == TransactionType.CREDIT

def test_negative_single_amount_is_debit():
    result = normalize_transactions(
        [
            make_row(
                debit=None,
                amount="-750.00",
            )
        ],
        StatementFileType.CSV,
    )

    transaction = result.transactions[0]

    assert transaction.amount == Decimal("750.00")
    assert transaction.transaction_type == TransactionType.DEBIT

def test_parse_money_with_currency_and_commas():
    assert parse_money("₹1,25,000.50") == Decimal("125000.50")

def test_parse_money_with_parentheses():
    assert parse_money("(1,200.00)") == Decimal("-1200.00")

def test_parses_supported_date_formats():
    assert parse_transaction_date("15/01/2026") == date(2026, 1, 15)
    assert parse_transaction_date("2026-01-15") == date(2026, 1, 15)

def test_invalid_date_is_retained_as_invalid_row():
    result = normalize_transactions(
        [make_row(transaction_date="not-a-date")],
        StatementFileType.CSV,
    )

    assert result.successful_rows == 0
    assert result.failed_rows == 1
    assert "Unsupported date format" in result.invalid_rows[0].errors[0]

def test_missing_description_is_invalid():
    result = normalize_transactions(
        [make_row(description="   ")],
        StatementFileType.CSV,
    )

    assert result.failed_rows == 1
    assert "Transaction description is missing." in result.invalid_rows[0].errors

def test_both_debit_and_credit_are_invalid():
    result = normalize_transactions(
        [make_row(debit="500", credit="200")],
        StatementFileType.CSV,
    )

    assert result.failed_rows == 1
    assert "Both debit and credit amounts are present." in result.invalid_rows[0].errors

def test_invalid_balance_makes_row_invalid():
    result = normalize_transactions(
        [make_row(balance="not-a-number")],
        StatementFileType.CSV,
    )

    assert result.failed_rows == 1
    assert any("Invalid balance" in error for error in result.invalid_rows[0].errors)

def test_result_tracks_successful_and_failed_rows():
    rows = [
        make_row(row_number=1),
        make_row(row_number=2, transaction_date="invalid"),
        make_row(row_number=3, debit=None, credit="100"),
    ]

    result = normalize_transactions(rows, StatementFileType.PDF)

    assert result.total_rows == 3
    assert result.successful_rows == 2
    assert result.failed_rows == 1
    assert len(result.transactions) == 2
    assert len(result.invalid_rows) == 1