
import pytest

from app.modules.statements.parser.csv_parser import parse_csv


def test_parse_csv_with_standard_headers():
    content = (
        b"Date,Description,Debit,Credit,Balance\n"
        b"2026-12-01,Amazon purchase,500,,9500\n"
        b"2026-12-02,Salary credited,,30000,39500\n"
    )

    rows = parse_csv(content)

    assert len(rows) == 2
    assert rows[0].transaction_date == "2026-12-01"
    assert rows[0].description == "Amazon purchase"
    assert rows[0].debit == "500"
    assert rows[0].credit is None
    assert rows[0].balance == "9500"

    assert rows[1].credit == "30000"
    assert rows[1].debit is None


def test_parse_csv_with_bank_specific_headers():
    content = (
        b"Txn Date,Narration,Withdrawal,Deposit,Closing Balance\n"
        b"2026-12-01,Shopping,500,,9500\n"
    )

    rows = parse_csv(content)

    assert len(rows) == 1
    assert rows[0].transaction_date == "2026-12-01"
    assert rows[0].description == "Shopping"
    assert rows[0].debit == "500"
    assert rows[0].balance == "9500"


def test_parse_csv_with_semicolon_delimiter():
    content = (
        b"Date;Description;Debit;Credit\n"
        b"2026-12-01;Shopping;500;\n"
    )

    rows = parse_csv(content)

    assert len(rows) == 1
    assert rows[0].description == "Shopping"


def test_parse_csv_skips_empty_rows():
    content = (
        b"Date,Description,Debit,Credit\n"
        b"2026-12-01,Shopping,500,\n"
        b",,,\n"
        b"2026-12-02,Salary,,30000\n"
    )

    rows = parse_csv(content)

    assert len(rows) == 2


def test_parse_csv_with_utf8_bom():
    content = (
        "\ufeffDate,Description,Debit,Credit\n"
        "2026-12-01,Shopping,500,\n"
    ).encode("utf-8")

    rows = parse_csv(content)

    assert len(rows) == 1
    assert rows[0].description == "Shopping"


def test_parse_csv_rejects_empty_content():
    with pytest.raises(ValueError, match="empty"):
        parse_csv(b"")


def test_parse_csv_rejects_invalid_encoding():
    with pytest.raises(ValueError, match="UTF-8"):
        parse_csv(b"\xff\xfe\x00")


def test_parse_csv_rejects_missing_required_columns():
    content = (
        b"Date,Debit,Credit\n"
        b"2026-12-01,500,\n"
    )

    with pytest.raises(ValueError, match="required CSV columns"):
        parse_csv(content)


def test_parse_csv_rejects_missing_debit_and_credit():
    content = (
        b"Date,Description,Balance\n"
        b"2026-12-01,Shopping,9500\n"
    )

    with pytest.raises(ValueError, match="debit or credit"):
        parse_csv(content)
