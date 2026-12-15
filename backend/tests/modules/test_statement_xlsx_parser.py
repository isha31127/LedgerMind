
from io import BytesIO

import pytest
from openpyxl import Workbook

from app.modules.statements.parser.xlsx_parser import parse_xlsx


def create_xlsx(rows: list[list]) -> bytes:
    workbook = Workbook()
    worksheet = workbook.active

    for row in rows:
        worksheet.append(row)

    output = BytesIO()
    workbook.save(output)
    workbook.close()

    return output.getvalue()


def test_parse_xlsx_standard_headers():
    content = create_xlsx([
        ["Date", "Description", "Debit", "Credit", "Balance"],
        ["2026-12-01", "Shopping", 500, None, 9500],
        ["2026-12-02", "Salary", None, 30000, 39500],
    ])

    rows = parse_xlsx(content)

    assert len(rows) == 2
    assert rows[0].description == "Shopping"
    assert rows[0].debit == "500"
    assert rows[0].balance == "9500"
    assert rows[1].credit == "30000"


def test_parse_xlsx_bank_specific_headers():
    content = create_xlsx([
        ["Txn Date", "Narration", "Withdrawal", "Deposit"],
        ["2026-12-01", "Shopping", 500, None],
    ])

    rows = parse_xlsx(content)

    assert len(rows) == 1
    assert rows[0].description == "Shopping"
    assert rows[0].debit == "500"


def test_parse_xlsx_finds_headers_below_title():
    content = create_xlsx([
        ["ABC Bank Statement"],
        ["Account Summary"],
        ["Date", "Description", "Debit", "Credit"],
        ["2026-12-01", "Shopping", 500, None],
    ])

    rows = parse_xlsx(content)

    assert len(rows) == 1
    assert rows[0].row_number == 4


def test_parse_xlsx_skips_empty_rows():
    content = create_xlsx([
        ["Date", "Description", "Debit", "Credit"],
        ["2026-12-01", "Shopping", 500, None],
        [None, None, None, None],
        ["2026-12-02", "Salary", None, 30000],
    ])

    rows = parse_xlsx(content)

    assert len(rows) == 2


def test_parse_xlsx_rejects_empty_content():
    with pytest.raises(ValueError, match="empty"):
        parse_xlsx(b"")


def test_parse_xlsx_rejects_unrecognized_headers():
    content = create_xlsx([
        ["Name", "Address", "Phone"],
        ["John", "Delhi", "123456"],
    ])

    with pytest.raises(ValueError, match="headers"):
        parse_xlsx(content)


def test_parse_xlsx_rejects_invalid_workbook():
    with pytest.raises(ValueError, match="workbook"):
        parse_xlsx(b"not an excel workbook")
