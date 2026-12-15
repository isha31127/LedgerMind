from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.enums import StatementFileType, TransactionType

class RawTransactionRow(BaseModel):
    """A transaction row exactly as extracted from a statement."""
    row_number: int = Field(gt=0)
    transaction_date: str | None = None
    description: str | None = None
    debit: str | None = None
    credit: str | None = None
    amount: str | None = None
    transaction_type: str | None = None
    balance: str | None = None

class ExtractedTransaction(BaseModel):
    """A normalized and validated transaction."""
    row_number: int
    transaction_date: date
    description: str
    amount: Decimal = Field(gt=0)
    transaction_type: TransactionType
    balance: Decimal | None = None

class InvalidTransactionRow(BaseModel):
    """A row that could not be converted into a valid transaction."""
    row_number: int
    raw_data: RawTransactionRow
    errors: list[str]

class StatementParseResult(BaseModel):
    """Combined result returned by any statement parser."""
    file_type: StatementFileType
    total_rows: int = 0
    successful_rows: int = 0
    failed_rows: int = 0

    transactions: list[ExtractedTransaction] = Field(default_factory=list)
    invalid_rows: list[InvalidTransactionRow] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
