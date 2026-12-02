from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------- Shared types ----------

PositiveMoney = Annotated[
    Decimal,
    Field(gt=0, max_digits=15, decimal_places=2),
]

RecurringFrequency = Literal[
    "weekly",
    "monthly",
    "quarterly",
    "yearly",
]

DetectionMethod = Literal["AI", "manual"]


class RecurringTransactionBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- Create ----------

class RecurringTransactionCreate(RecurringTransactionBase):
    account_id: UUID | None = None
    category_id: UUID | None = None
    merchant: Annotated[str, Field(max_length=255)] | None = None
    amount: PositiveMoney
    frequency: RecurringFrequency
    next_expected_date: date | None = None
    detection_method: DetectionMethod = "manual"


# ---------- Update ----------

class RecurringTransactionUpdate(RecurringTransactionBase):
    account_id: UUID | None = None
    category_id: UUID | None = None
    merchant: Annotated[str, Field(max_length=255)] | None = None
    amount: PositiveMoney | None = None
    frequency: RecurringFrequency | None = None
    next_expected_date: date | None = None
    detection_method: DetectionMethod | None = None

    @field_validator(
        "amount",
        "frequency",
        "detection_method",
        mode="before",
    )
    @classmethod
    def reject_null_for_non_nullable_fields(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


# ---------- Response ----------

class RecurringTransactionResponse(RecurringTransactionBase):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    user_id: UUID
    account_id: UUID | None
    category_id: UUID | None
    merchant: str | None
    amount: Decimal
    frequency: RecurringFrequency
    next_expected_date: date | None
    detection_method: DetectionMethod
    created_at: datetime