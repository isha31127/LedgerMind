from io import BytesIO

import pdfplumber

from app.modules.statements.parser.headers import map_headers
from app.modules.statements.parser.schemas import RawTransactionRow

def _clean_cell(value: object) -> str | None:
    """Convert a PDF table cell into a clean string."""
    if value is None:
        return None

    cleaned = str(value).strip()
    return cleaned or None

def _find_header_row(
    table: list[list],
) -> tuple[int, dict[str, int]] | None:
    """Find the transaction header row within a PDF table."""
    for index, row in enumerate(table[:20]):
        headers = [_clean_cell(cell) or "" for cell in row]
        mapping = map_headers(headers)

        has_required_columns = (
            "transaction_date" in mapping
            and "description" in mapping
            and (
                "debit" in mapping
                or "credit" in mapping
            )
        )

        if has_required_columns:
            return index, mapping

    return None

def parse_pdf(content: bytes) -> list[RawTransactionRow]:
    """Extract raw transaction rows from a text-based PDF statement."""
    if not content:
        raise ValueError("PDF file is empty.")

    extracted_rows: list[RawTransactionRow] = []
    recognized_table = False
    row_number = 0

    try:
        with pdfplumber.open(BytesIO(content)) as pdf:
            if not pdf.pages:
                raise ValueError("PDF contains no pages.")

            for page in pdf.pages:
                tables = page.extract_tables() or []

                for table in tables:
                    if not table:
                        continue

                    header_result = _find_header_row(table)

                    if header_result is None:
                        continue

                    recognized_table = True
                    header_index, mapping = header_result

                    for row in table[header_index + 1:]:
                        if not row or not any(
                            _clean_cell(cell) for cell in row
                        ):
                            continue

                        def get_value(field: str) -> str | None:
                            column_index = mapping.get(field)

                            if column_index is None:
                                return None

                            if column_index >= len(row):
                                return None

                            return _clean_cell(row[column_index])

                        row_number += 1

                        extracted_rows.append(
                            RawTransactionRow(
                                row_number=row_number,
                                transaction_date=get_value("transaction_date"),
                                description=get_value("description"),
                                debit=get_value("debit"),
                                credit=get_value("credit"),
                                balance=get_value("balance"),
                                amount=get_value("amount"),
                                transaction_type=get_value("transaction_type"),
                            )
                        )

    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(
            "Unable to read PDF. The file may be invalid or corrupted."
        ) from exc

    if not recognized_table:
        raise ValueError(
            "No recognizable transaction table found in the PDF. "
            "The PDF may be scanned or use an unsupported layout."
        )

    if not extracted_rows:
        raise ValueError(
            "A transaction table was found, but it contains no data rows."
        )

    return extracted_rows