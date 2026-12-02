from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator


# ---------- Shared types ----------

Money = Annotated[
    Decimal,
    Field(gt=0, max_digits=15, decimal_places=2),
]

AlertThreshold = Annotated[
    Decimal,
    Field(ge=0, le=100, max_digits=5, decimal_places=2),
]

BudgetPeriod = Literal["weekly", "monthly", "yearly"]


class BudgetBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- Create ----------

class BudgetCreate(BudgetBase):
    category_id: UUID
    limit_amount: Money
    period: BudgetPeriod
    start_date: date
    end_date: date | None = None
    alert_threshold: AlertThreshold = Decimal("80")

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        return self


# ---------- Update ----------

class BudgetUpdate(BudgetBase):
    category_id: UUID | None = None
    limit_amount: Money | None = None
    period: BudgetPeriod | None = None
    start_date: date | None = None
    end_date: date | None = None
    alert_threshold: AlertThreshold | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_null_for_non_nullable_fields(cls, data):
        if isinstance(data, dict):
            non_nullable_fields = {
                "category_id",
                "limit_amount",
                "period",
                "start_date",
                "alert_threshold",
            }

            for field in non_nullable_fields:
                if field in data and data[field] is None:
                    raise ValueError(f"{field} cannot be null")

        return data

    @model_validator(mode="after")
    def validate_date_range_when_both_provided(self):
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError("end_date cannot be earlier than start_date")
        return self


# ---------- Response ----------

class BudgetResponse(BudgetBase):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    user_id: UUID
    category_id: UUID
    limit_amount: Decimal
    period: BudgetPeriod
    start_date: date
    end_date: date | None
    alert_threshold: Decimal
    created_at: datetime