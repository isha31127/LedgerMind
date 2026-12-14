
from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, model_validator

from app.modules.budgets.analysis_schema import BudgetAnalysisResponse
from app.modules.goals.schema import GoalResponse


class FinancialSummaryBase(BaseModel):
    model_config = ConfigDict(extra="forbid")


class FinancialSummaryRequest(FinancialSummaryBase):
    """Reporting period for the financial summary."""

    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.end_date < self.start_date:
            raise ValueError(
                "end_date cannot be earlier than start_date"
            )
        return self


class CategorySpendingSummary(FinancialSummaryBase):
    """Spending information for an individual category."""

    category_id: UUID | None
    category_name: str

    total_spending: Decimal
    percentage_of_total: Decimal


class FinancialSummaryResponse(FinancialSummaryBase):
    """Consolidated financial summary for a reporting period."""

    start_date: date
    end_date: date

    total_income: Decimal
    total_expenses: Decimal
    net_savings: Decimal

    category_wise_spending: list[CategorySpendingSummary]
    major_spending_categories: list[CategorySpendingSummary]

    budget_summary: BudgetAnalysisResponse
    goal_progress: list[GoalResponse]
