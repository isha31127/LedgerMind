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


class StatementFileType(StrEnum):
    """Supported bank statement file formats for upload."""

    CSV = "CSV"
    XLSX = "XLSX"
    PDF = "PDF"


class StatementUploadStatus(StrEnum):
    """Workflow lifecycle statuses for uploaded bank statements."""

    UPLOADED = "UPLOADED"
    VALIDATING = "VALIDATING"
    VALIDATED = "VALIDATED"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
