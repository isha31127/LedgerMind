from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

PositiveMoney = Annotated[
    Decimal,
    Field(gt=0, max_digits=15, decimal_places=2),
]

MerchantName = Annotated[str, Field(max_length=255)]

RecurringFrequency = Literal[
    "weekly",
    "monthly",
    "quarterly",
    "yearly",
]

RecurringStatus = Literal[
    "active",
    "paused",
    "completed",
]

DetectionMethod = Literal["AI", "manual"]

class RecurringTransactionBase(BaseModel):
    model_config = ConfigDict(extra="forbid")

class RecurringTransactionCreate(RecurringTransactionBase):
    account_id: UUID | None = None
    category_id: UUID | None = None
    merchant: MerchantName | None = None
    amount: PositiveMoney
    frequency: RecurringFrequency
    start_date: date
    end_date: date | None = None
    next_expected_date: date | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date")
        return self

class RecurringTransactionUpdate(RecurringTransactionBase):
    account_id: UUID | None = None
    category_id: UUID | None = None
    merchant: MerchantName | None = None
    amount: PositiveMoney | None = None
    frequency: RecurringFrequency | None = None
    start_date: date | None = None
    end_date: date | None = None
    next_expected_date: date | None = None
    status: RecurringStatus | None = None

    @model_validator(mode="after")
    def validate_non_nullable_fields(self):
        for field_name in (
            "amount",
            "frequency",
            "start_date",
            "status",
        ):
            if (
                field_name in self.model_fields_set
                and getattr(self, field_name) is None
            ):
                raise ValueError(f"{field_name} cannot be null")

        return self


class RecurringTransactionResponse(RecurringTransactionBase):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    user_id: UUID
    account_id: UUID | None
    category_id: UUID | None
    merchant: str | None
    amount: Decimal
    frequency: RecurringFrequency
    start_date: date
    end_date: date | None
    next_expected_date: date | None
    status: RecurringStatus
    detection_method: DetectionMethod
    created_at: datetime
