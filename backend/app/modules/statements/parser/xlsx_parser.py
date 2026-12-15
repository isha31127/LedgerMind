from datetime import date, datetime
from io import BytesIO

from openpyxl import load_workbook

from app.modules.statements.parser.headers import map_headers
from app.modules.statements.parser.schemas import RawTransactionRow

def _to_string(value: object) -> str | None:
    """Convert an Excel cell value into a string."""

    if value is None:
        return None

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    result = str(value).strip()

    return result if result else None

def parse_xlsx(content: bytes) -> list[RawTransactionRow]:
    """Extract transaction rows from an XLSX statement."""

    if not content:
        raise ValueError("XLSX file is empty.")

    try:
        workbook = load_workbook(
            BytesIO(content),
            read_only=True,
            data_only=True,
        )
    except Exception as exc:
        raise ValueError(
            "Unable to read XLSX workbook."
        ) from exc

    try:
        for worksheet in workbook.worksheets:
            header_row = None
            column_mapping = {}

            # Search the first 20 rows for the header.
            for row_number, row in enumerate(
                worksheet.iter_rows(
                    min_row=1,
                    max_row=20,
                    values_only=True,
                ),
                start=1,
            ):
                headers = [
                    _to_string(value) or ""
                    for value in row
                ]

                mapping = map_headers(headers)

                required = {
                    "transaction_date",
                    "description",
                }

                if (
                    required.issubset(mapping)
                    and {"debit", "credit"} & mapping.keys()
                ):
                    header_row = row_number
                    column_mapping = mapping
                    break

            if header_row is None:
                continue

            extracted_rows = []

            for row_number, row in enumerate(
                worksheet.iter_rows(
                    min_row=header_row + 1,
                    values_only=True,
                ),
                start=header_row + 1,
            ):
                if not any(value is not None for value in row):
                    continue

                def get_value(field: str) -> str | None:
                    index = column_mapping.get(field)

                    if index is None or index >= len(row):
                        return None

                    return _to_string(row[index])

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

            return extracted_rows

        raise ValueError(
            "No worksheet with recognizable transaction headers found."
        )

    finally:
        workbook.close()