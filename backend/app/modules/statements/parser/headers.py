import re

HEADER_ALIASES = {
    "transaction_date": {
        "date",
        "transaction date",
        "txn date",
        "value date",
        "posting date",
    },
    "description": {
        "description",
        "narration",
        "particulars",
        "remarks",
        "transaction details",
    },
    "debit": {
        "debit",
        "withdrawal",
        "withdrawals",
        "dr",
        "debit amount",
    },
    "credit": {
        "credit",
        "deposit",
        "deposits",
        "cr",
        "credit amount",
    },
    "balance": {
        "balance",
        "closing balance",
        "running balance",
    },
    "amount": {
    "amount",
    "transaction amount",
    "txn amount",
    "value",
    },

    "transaction_type": {
        "type",
        "transaction type",
        "txn type",
        "dr/cr",
        "debit/credit",
    },
}


def normalize_header(header: str) -> str:
    """Normalize a column header for alias matching."""
    return re.sub(
        r"\s+",
        " ",
        header.strip().lower().replace("_", " "),
    )


def map_headers(headers: list[str]) -> dict[str, int]:
    """Map standard field names to their column indexes."""

    normalized = {
        normalize_header(header): index
        for index, header in enumerate(headers)
        if header
    }

    mapping = {}

    for standard_name, aliases in HEADER_ALIASES.items():
        for alias in aliases:
            if alias in normalized:
                mapping[standard_name] = normalized[alias]
                break

    return mapping
