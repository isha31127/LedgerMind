from unittest.mock import MagicMock

import pytest

from app.modules.statements.parser import pdf_parser

def make_pdf_mock(tables_per_page):
    """Create a mock PDF with the supplied tables on each page."""
    pages = []

    for tables in tables_per_page:
        page = MagicMock()
        page.extract_tables.return_value = tables
        pages.append(page)

    pdf = MagicMock()
    pdf.pages = pages
    pdf.__enter__.return_value = pdf
    pdf.__exit__.return_value = None

    return pdf

def test_parse_pdf_extracts_transactions(monkeypatch):
    tables = [[
        ["Date", "Description", "Debit", "Credit", "Balance"],
        ["2026-01-01", "Grocery", "500", None, "9500"],
        ["2026-01-02", "Salary", None, "20000", "29500"],
    ]]

    pdf = make_pdf_mock([tables])
    monkeypatch.setattr(
        pdf_parser.pdfplumber,
        "open",
        lambda _: pdf,
    )

    result = pdf_parser.parse_pdf(b"fake pdf content")

    assert len(result) == 2
    assert result[0].row_number == 1
    assert result[0].description == "Grocery"
    assert result[0].debit == "500"
    assert result[1].description == "Salary"
    assert result[1].credit == "20000"

def test_parse_pdf_finds_headers_below_title(monkeypatch):
    tables = [[
        ["Account Statement"],
        ["Generated on 2026-01-01"],
        ["Date", "Description", "Debit", "Credit"],
        ["2026-01-03", "Fuel", "1000", None],
    ]]

    pdf = make_pdf_mock([tables])
    monkeypatch.setattr(
        pdf_parser.pdfplumber,
        "open",
        lambda _: pdf,
    )

    result = pdf_parser.parse_pdf(b"fake pdf content")

    assert len(result) == 1
    assert result[0].description == "Fuel"

def test_parse_pdf_extracts_multiple_pages(monkeypatch):
    first_page = [[
        ["Date", "Description", "Debit", "Credit"],
        ["2026-01-01", "Groceries", "500", None],
    ]]

    second_page = [[
        ["Date", "Description", "Debit", "Credit"],
        ["2026-01-02", "Transport", "200", None],
    ]]

    pdf = make_pdf_mock([first_page, second_page])
    monkeypatch.setattr(
        pdf_parser.pdfplumber,
        "open",
        lambda _: pdf,
    )

    result = pdf_parser.parse_pdf(b"fake pdf content")

    assert len(result) == 2
    assert result[0].row_number == 1
    assert result[1].row_number == 2
    assert result[1].description == "Transport"

def test_parse_pdf_skips_empty_rows(monkeypatch):
    tables = [[
        ["Date", "Description", "Debit", "Credit"],
        [None, None, None, None],
        ["2026-01-01", "Shopping", "300", None],
        ["", "", "", ""],
    ]]

    pdf = make_pdf_mock([tables])
    monkeypatch.setattr(
        pdf_parser.pdfplumber,
        "open",
        lambda _: pdf,
    )

    result = pdf_parser.parse_pdf(b"fake pdf content")

    assert len(result) == 1
    assert result[0].description == "Shopping"

def test_parse_pdf_rejects_empty_content():
    with pytest.raises(ValueError, match="empty"):
        pdf_parser.parse_pdf(b"")

def test_parse_pdf_rejects_unrecognized_tables(monkeypatch):
    tables = [[
        ["Name", "Address", "Phone"],
        ["John", "Delhi", "12345"],
    ]]

    pdf = make_pdf_mock([tables])
    monkeypatch.setattr(
        pdf_parser.pdfplumber,
        "open",
        lambda _: pdf,
    )

    with pytest.raises(ValueError, match="No recognizable transaction table"):
        pdf_parser.parse_pdf(b"fake pdf content")

def test_parse_pdf_rejects_table_without_data_rows(monkeypatch):
    tables = [[
        ["Date", "Description", "Debit", "Credit"],
    ]]

    pdf = make_pdf_mock([tables])
    monkeypatch.setattr(
        pdf_parser.pdfplumber,
        "open",
        lambda _: pdf,
    )

    with pytest.raises(ValueError, match="contains no data rows"):
        pdf_parser.parse_pdf(b"fake pdf content")

def test_parse_pdf_handles_corrupted_pdf(monkeypatch):
    def raise_error(_):
        raise RuntimeError("Invalid PDF")

    monkeypatch.setattr(
        pdf_parser.pdfplumber,
        "open",
        raise_error,
    )

    with pytest.raises(ValueError, match="invalid or corrupted"):
        pdf_parser.parse_pdf(b"fake pdf content")