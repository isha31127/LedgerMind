
from unittest.mock import Mock, patch

import pytest

from app.modules.statements.parser.dispatcher import parse_statement_content
from app.modules.statements.parser.schemas import RawTransactionRow
from app.schemas.enums import StatementFileType, TransactionType


@pytest.mark.parametrize(
    "file_type",
    [
        StatementFileType.CSV,
        StatementFileType.XLSX,
        StatementFileType.PDF,
    ],
)
def test_dispatches_to_correct_parser(file_type):
    rows = [
        RawTransactionRow(
            row_number=1,
            transaction_date="2026-01-15",
            description="Test transaction",
            debit="500",
        )
    ]

    parser = Mock(return_value=rows)

    with patch.dict(
        "app.modules.statements.parser.dispatcher.PARSERS",
        {file_type: parser},
    ):
        result = parse_statement_content(b"test content", file_type)

    parser.assert_called_once_with(b"test content")
    assert result.total_rows == 1
    assert result.successful_rows == 1
    assert result.transactions[0].transaction_type == TransactionType.DEBIT


def test_invalid_row_is_preserved_by_dispatcher():
    rows = [
        RawTransactionRow(
            row_number=1,
            transaction_date="invalid-date",
            description="Test transaction",
            debit="500",
        )
    ]

    parser = Mock(return_value=rows)

    with patch.dict(
        "app.modules.statements.parser.dispatcher.PARSERS",
        {StatementFileType.CSV: parser},
    ):
        result = parse_statement_content(
            b"test content",
            StatementFileType.CSV,
        )

    assert result.failed_rows == 1
    assert len(result.invalid_rows) == 1
