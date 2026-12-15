
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from app.modules.statements.parser.schemas import (
    ExtractedTransaction,
    InvalidTransactionRow,
    RawTransactionRow,
    StatementParseResult,
)
from app.schemas.enums import StatementFileType, TransactionType

DATE_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%m/%d/%Y",
    "%d-%b-%Y",
    "%d %b %Y",
    "%d-%B-%Y",
    "%d %B %Y",
)

def parse_transaction_date(value: str | None) -> date:
    """Parse a statement date into a Python date."""
    if not value:
        raise ValueError("Transaction date is missing.")

    cleaned = value.strip()

    try:
        return date.fromisoformat(cleaned[:10])
    except ValueError:
        pass

    for date_format in DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, date_format).date()
        except ValueError:
            continue

    raise ValueError(f"Unsupported date format: {value}")

def parse_money(value: str | None) -> Decimal:
    """Convert a formatted currency value into Decimal."""
    if value is None or not value.strip():
        raise ValueError("Amount is missing.")

    cleaned = value.strip().upper()

    is_negative = cleaned.startswith("(") and cleaned.endswith(")")
    if is_negative:
        cleaned = cleaned[1:-1].strip()

    cleaned = re.sub(r"\b(INR|RS\.?)\b", "", cleaned)
    cleaned = re.sub(r"[₹$€£,\s]", "", cleaned)

    if not cleaned:
        raise ValueError("Amount is missing.")

    try:
        amount = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid monetary amount: {value}") from exc

    if not amount.is_finite():
        raise ValueError(f"Invalid monetary amount: {value}")

    if is_negative:
        amount = -abs(amount)

    return amount

def _resolve_transaction_amount(row: RawTransactionRow,) -> tuple[Decimal, TransactionType]:
    """Determine transaction amount and debit/credit type."""
    if row.debit is not None or row.credit is not None:
        if row.debit is not None and row.credit is not None:
            raise ValueError(
                "Both debit and credit amounts are present."
            )

        raw_amount = row.debit if row.debit is not None else row.credit
        amount = parse_money(raw_amount)

        if amount <= 0:
            raise ValueError(
                "Debit and credit amounts must be positive."
            )

        transaction_type = (
            TransactionType.DEBIT
            if row.debit is not None
            else TransactionType.CREDIT
        )

        return amount, transaction_type

    amount = parse_money(row.amount)

    if amount == 0:
        raise ValueError("Transaction amount must be greater than zero.")

    raw_type = (row.transaction_type or "").strip().lower()

    if raw_type in {"debit", "dr", "withdrawal", "withdraw"}:
        transaction_type = TransactionType.DEBIT
    elif raw_type in {"credit", "cr", "deposit"}:
        transaction_type = TransactionType.CREDIT
    elif amount < 0:
        # A negative signed amount represents a debit.
        transaction_type = TransactionType.DEBIT
    else:
        raise ValueError(
            "Transaction type is missing or invalid for a positive amount."
        )

    return abs(amount), transaction_type

def normalize_transactions(
    rows: list[RawTransactionRow],
    file_type: StatementFileType,
) -> StatementParseResult:
    """Normalize raw statement rows and retain row-level validation errors."""
    valid_transactions: list[ExtractedTransaction] = []
    invalid_rows: list[InvalidTransactionRow] = []

    for row in rows:
        errors: list[str] = []

        try:
            transaction_date = parse_transaction_date(
                row.transaction_date
            )
        except ValueError as exc:
            errors.append(str(exc))
            transaction_date = None

        description = (row.description or "").strip()
        if not description:
            errors.append("Transaction description is missing.")

        try:
            amount, transaction_type = _resolve_transaction_amount(row)
        except ValueError as exc:
            errors.append(str(exc))
            amount = None
            transaction_type = None

        balance = None
        if row.balance is not None:
            try:
                balance = parse_money(row.balance)
            except ValueError as exc:
                errors.append(f"Invalid balance: {exc}")

        if errors:
            invalid_rows.append(
                InvalidTransactionRow(
                    row_number=row.row_number,
                    raw_data=row,
                    errors=errors,
                )
            )
            continue

        valid_transactions.append(
            ExtractedTransaction(
                row_number=row.row_number,
                transaction_date=transaction_date,
                description=description,
                amount=amount,
                transaction_type=transaction_type,
                balance=balance,
            )
        )

    return StatementParseResult(
        file_type=file_type,
        total_rows=len(rows),
        successful_rows=len(valid_transactions),
        failed_rows=len(invalid_rows),
        transactions=valid_transactions,
        invalid_rows=invalid_rows,
    )