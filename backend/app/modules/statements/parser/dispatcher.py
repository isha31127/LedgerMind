
from app.modules.statements.parser.csv_parser import parse_csv
from app.modules.statements.parser.normalizer import normalize_transactions
from app.modules.statements.parser.pdf_parser import parse_pdf
from app.modules.statements.parser.schemas import (
    RawTransactionRow,
    StatementParseResult,
)
from app.modules.statements.parser.xlsx_parser import parse_xlsx
from app.schemas.enums import StatementFileType


PARSERS = {
    StatementFileType.CSV: parse_csv,
    StatementFileType.XLSX: parse_xlsx,
    StatementFileType.PDF: parse_pdf,
}


def extract_statement_rows(
    content: bytes,
    file_type: StatementFileType,
) -> list[RawTransactionRow]:
    """Extract raw transaction rows from a supported statement file."""

    parser = PARSERS.get(file_type)

    if parser is None:
        raise ValueError(f"Unsupported statement file type: {file_type}")

    return parser(content)


def normalize_statement_rows(
    raw_rows: list[RawTransactionRow],
    file_type: StatementFileType,
) -> StatementParseResult:
    """Normalize extracted rows into validated transactions."""

    return normalize_transactions(raw_rows, file_type)


def parse_statement_content(
    content: bytes,
    file_type: StatementFileType,
) -> StatementParseResult:
    """Extract and normalize statement content."""

    raw_rows = extract_statement_rows(content, file_type)

    return normalize_statement_rows(raw_rows, file_type)
