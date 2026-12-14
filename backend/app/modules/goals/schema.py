from datetime import datetime, timezone
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID
from datetime import date, datetime, timezone


from pydantic import BaseModel, ConfigDict, Field, field_validator


# ---------- Shared types ----------

PositiveMoney = Annotated[
    Decimal,
    Field(gt=0, max_digits=15, decimal_places=2),
]

NonNegativeMoney = Annotated[
    Decimal,
    Field(ge=0, max_digits=15, decimal_places=2),
]

GoalPriority = Literal[1, 2, 3]
GoalStatus = Literal["active", "completed", "paused"]


class GoalBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ==================================================
# FINANCIAL GOALS
# ==================================================

# ---------- Create ----------

class GoalCreate(GoalBase):
    title: Annotated[str, Field(min_length=1, max_length=150)]
    description: str | None = None
    target_amount: PositiveMoney
    monthly_contribution: NonNegativeMoney = Decimal("0")
    target_date: datetime | None = None
    priority: GoalPriority
    status: GoalStatus = "active"


# ---------- Update ----------

class GoalUpdate(GoalBase):
    title: Annotated[str, Field(min_length=1, max_length=150)] | None = None
    description: str | None = None
    target_amount: PositiveMoney | None = None
    monthly_contribution: NonNegativeMoney | None = None
    target_date: datetime | None = None
    priority: GoalPriority | None = None
    status: GoalStatus | None = None

    @field_validator(
        "title",
        "target_amount",
        "monthly_contribution",
        "priority",
        "status",
        mode="before",
    )
    @classmethod
    def reject_null_for_non_nullable_fields(cls, value):
        if value is None:
            raise ValueError("This field cannot be null")
        return value


# ---------- Response ----------

class GoalResponse(GoalBase):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    user_id: UUID
    title: str
    description: str | None
    target_amount: Decimal
    current_amount: Decimal
    total_contributed: Decimal
    remaining_amount: Decimal
    completion_percentage: Decimal
    monthly_contribution: Decimal
    target_date: datetime | None
    priority: GoalPriority
    status: GoalStatus
    created_at: datetime| None


# ==================================================
# GOAL CONTRIBUTIONS
# ==================================================

# ---------- Create ----------

class ContributionCreate(GoalBase):
    amount: PositiveMoney
    contribution_date: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    @field_validator("contribution_date")
    @classmethod
    def validate_timezone(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("contribution_date must include a timezone")
        return value


# ---------- Response ----------

class ContributionResponse(GoalBase):
    model_config = ConfigDict(from_attributes=True, extra="forbid")

    id: UUID
    goal_id: UUID
    amount: Decimal
    contribution_date: datetime
    created_at: datetime