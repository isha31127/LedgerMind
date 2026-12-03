from enum import StrEnum


class AccountType(StrEnum):
    """Supported financial account types from docs/database-design.md."""

    BANK = "bank"
    CREDIT_CARD = "credit_card"
    UPI_WALLET = "upi_wallet"
    CASH = "cash"


class CategoryTransactionType(StrEnum):
    """Supported transaction types for transaction categories."""

    DEBIT = "debit"
    CREDIT = "credit"
    BOTH = "both"


class TransactionType(StrEnum):
    """Supported transaction directions for individual transactions."""

    DEBIT = "debit"
    CREDIT = "credit"


class TransactionSource(StrEnum):
    """Supported ingestion sources for financial transactions."""

    CSV = "CSV"
    XLSX = "XLSX"
    PDF = "PDF"
    MANUAL = "manual"
    API = "API"
