from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints


def validate_currency_code(value: str) -> str:
    """Validate and normalize a 3-letter alphabetic currency code (CHAR(3))."""
    normalized = value.strip().upper()
    if len(normalized) != 3 or not (normalized.isascii() and normalized.isalpha()):
        raise ValueError(
            "Currency must be a 3-letter alphabetic code (e.g., INR, USD)."
        )
    return normalized

def validate_utc_datetime(value: datetime) -> datetime:
    """Require a timezone-aware datetime and normalize it to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Datetime must include timezone information.")

    return value.astimezone(UTC)


UTCDateTime = Annotated[
    datetime,
    AfterValidator(validate_utc_datetime),
]

class RequestSchema(BaseModel):
    """Base schema for API request payloads; forbids unexpected or generated fields."""

    model_config = ConfigDict(extra="forbid")

CurrencyCode = Annotated[
    str,
    AfterValidator(validate_currency_code),
]

Numeric15_2 = Annotated[
    Decimal,
    Field(
        max_digits=15,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]

PositiveNumeric15_2 = Annotated[
    Decimal,
    Field(
        gt=Decimal(0),
        max_digits=15,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]


def stripped_string(max_length: int, *, min_length: int = 1) -> Any:
    """Return a constrained string type that strips surrounding whitespace."""
    return Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=min_length,
            max_length=max_length,
        ),
    ]
