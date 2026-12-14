
from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class BudgetAnalysisBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BudgetCategoryAnalysis(BudgetAnalysisBase):
    """Spending and budget utilization for one category."""

    category_id: UUID
    category_name: str

    allocated_budget: Decimal
    actual_spending: Decimal
    remaining_budget: Decimal

    utilization_percentage: Decimal | None
    is_overspent: bool
    has_budget: bool


class BudgetAnalysisResponse(BudgetAnalysisBase):
    """Overall budget utilization and spending summary."""

    start_date: date
    end_date: date

    total_allocated_budget: Decimal
    total_actual_spending: Decimal
    total_remaining_budget: Decimal

    utilization_percentage: Decimal | None
    overspending_categories: list[BudgetCategoryAnalysis]
    categories: list[BudgetCategoryAnalysis]


class BudgetAnalysisRequest(BudgetAnalysisBase):
    """Date range for budget utilization analysis."""

    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        return self
