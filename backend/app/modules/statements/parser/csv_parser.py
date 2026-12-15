import csv
import io

from app.modules.statements.parser.headers import (map_headers,)
from app.modules.statements.parser.schemas import RawTransactionRow


def normalize_header(header: str) -> str:
    """Normalize a column header for alias matching."""
    return re.sub(r"\s+", " ", header.strip().lower().replace("_", " "))

def detect_delimiter(sample: str) -> str:
    """Detect common CSV delimiters."""
    try:
        return csv.Sniffer().sniff(
            sample,
            delimiters=",;\t|",
        ).delimiter
    except csv.Error:
        return ","

def parse_csv(content: bytes) -> list[RawTransactionRow]:
    """Extract raw transaction rows from CSV statement content."""

    try:
        decoded = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(
            "CSV file must contain valid UTF-8 text."
        ) from exc

    if not decoded.strip():
        raise ValueError("CSV file is empty.")

    delimiter = detect_delimiter(decoded[:8192])

    try:
        reader = csv.DictReader(
            io.StringIO(decoded),
            delimiter=delimiter,
        )

        if not reader.fieldnames:
            raise ValueError("CSV header row is missing.")

        column_mapping = {
            field: reader.fieldnames[index]
            for field, index in map_headers(reader.fieldnames).items()
        }

        required_columns = {"transaction_date", "description"}

        missing_columns = required_columns - column_mapping.keys()

        if missing_columns:
            raise ValueError(
                "Missing required CSV columns: "
                + ", ".join(sorted(missing_columns))
            )

        if not {"debit", "credit"} & column_mapping.keys():
            raise ValueError(
                "CSV must contain a debit or credit column."
            )

        extracted_rows = []

        for row in reader:
            if not row or not any(
                value and value.strip()
                for value in row.values()
                if isinstance(value, str)
            ):
                continue

            def get_value(field: str) -> str | None:
                column = column_mapping.get(field)

                if column is None:
                    return None

                value = row.get(column)

                if value is None or not value.strip():
                    return None

                return value.strip()

            extracted_rows.append(
                RawTransactionRow(
                    row_number=reader.line_num,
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

    except csv.Error as exc:
        raise ValueError(
            "Unable to parse malformed CSV statement."
        ) from exc
