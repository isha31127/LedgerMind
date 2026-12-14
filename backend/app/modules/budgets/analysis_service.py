
import calendar
import logging
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from uuid import UUID
from psycopg import Connection

import psycopg

from app.core.exceptions import AppError, DatabaseOperationError
from app.modules.budgets.analysis_repository import (
    BudgetAnalysisRepository,
)
from app.modules.budgets.analysis_schema import (
    BudgetAnalysisResponse,
    BudgetCategoryAnalysis,
)

logger = logging.getLogger(__name__)

ZERO = Decimal("0.00")
ONE_HUNDRED = Decimal("100")
CENT = Decimal("0.01")


def _add_months(anchor: date, months: int) -> date:
    """Add calendar months while preserving the anchored day where possible."""
    month_index = anchor.month - 1 + months
    year = anchor.year + month_index // 12
    month = month_index % 12 + 1

    day = min(anchor.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _add_years(anchor: date, years: int) -> date:
    """Add calendar years while handling leap-day anchors."""
    year = anchor.year + years
    day = min(anchor.day, calendar.monthrange(year, anchor.month)[1])
    return date(year, anchor.month, day)


def _next_period_start(
    anchor: date,
    period: str,
    period_index: int,
) -> date:
    """Calculate the start of a recurring period from its original anchor."""
    if period == "weekly":
        return anchor + timedelta(days=7 * period_index)

    if period == "monthly":
        return _add_months(anchor, period_index)

    if period == "yearly":
        return _add_years(anchor, period_index)

    raise ValueError(f"Unsupported budget period: {period}")



def calculate_budget_allocation(
    budget: dict[str, Any],
    analysis_start: date,
    analysis_end: date,
) -> Decimal:
    """
    Calculate prorated allocation for a recurring budget.

    Budget periods are anchored to the original start_date.
    Both budget and analysis date ranges are inclusive.
    """
    anchor = budget["start_date"]
    budget_end = budget["end_date"]

    effective_start = max(anchor, analysis_start)
    effective_end = min(
        budget_end or analysis_end,
        analysis_end,
    )

    if effective_start > effective_end:
        return ZERO

    limit_amount = Decimal(str(budget["limit_amount"]))
    period = budget["period"]

    # Find the recurring period containing effective_start.
    if period == "weekly":
        period_index = max(
            0,
            (effective_start - anchor).days // 7,
        )
    elif period == "monthly":
        period_index = max(
            0,
            (effective_start.year - anchor.year) * 12
            + effective_start.month - anchor.month,
        )
    elif period == "yearly":
        period_index = max(
            0,
            effective_start.year - anchor.year,
        )
    else:
        raise ValueError(f"Unsupported budget period: {period}")

    # Correct the index to identify the actual anchored period.
    while (
        period_index > 0
        and _next_period_start(anchor, period, period_index)
        > effective_start
    ):
        period_index -= 1

    while (
        _next_period_start(anchor, period, period_index + 1)
        <= effective_start
    ):
        period_index += 1

    allocation = ZERO

    # Calculate allocation for every overlapping recurring period.
    while True:
        period_start = _next_period_start(
            anchor,
            period,
            period_index,
        )

        next_start = _next_period_start(
            anchor,
            period,
            period_index + 1,
        )

        period_end = next_start - timedelta(days=1)

        if period_start > effective_end:
            break

        overlap_start = max(period_start, effective_start)
        overlap_end = min(period_end, effective_end)

        if overlap_start <= overlap_end:
            overlapping_days = Decimal(
                (overlap_end - overlap_start).days + 1
            )

            period_days = Decimal(
                (period_end - period_start).days + 1
            )

            allocation += (
                limit_amount * overlapping_days / period_days
            )

        period_index += 1

    return allocation.quantize(
        CENT,
        rounding=ROUND_HALF_UP,
    )


class BudgetAnalysisService:
    """Business logic for budget utilization and spending analysis."""

    def __init__(
        self,
        repository: BudgetAnalysisRepository | None = None,
    ):
        self._repo = repository or BudgetAnalysisRepository()

    def analyze(
            self,
            conn: Connection,
            user_id: UUID,
            start_date: date,
            end_date: date,
    ) -> BudgetAnalysisResponse:
        """Generate an overall budget utilization summary."""
        if end_date < start_date:
            from app.core.exceptions import BusinessValidationError

            raise BusinessValidationError(
                "end_date cannot be earlier than start_date"
            )

        try:
            budgets = self._repo.get_budget_records_for_analysis(
                conn,
                user_id,
                start_date,
                end_date,
            )

            spending_rows = (
                self._repo.get_category_spending_for_analysis(
                    conn,
                    user_id,
                    start_date,
                    end_date,
                )
            )

        except AppError:
            raise
        except psycopg.Error as exc:
            logger.exception("Database error during budget analysis")
            raise DatabaseOperationError(
                "Unable to calculate budget analysis"
            ) from exc

        # Aggregate budget allocations by category.
        category_data: dict[UUID, dict[str, Any]] = {}

        for budget in budgets:
            category_id = budget["category_id"]

            if category_id not in category_data:
                category_data[category_id] = {
                    "category_name": budget["category_name"],
                    "allocated_budget": ZERO,
                    "actual_spending": ZERO,
                    "has_budget": True,
                }

            category_data[category_id]["allocated_budget"] += (
                calculate_budget_allocation(
                    budget,
                    start_date,
                    end_date,
                )
            )

        # Add actual spending, including categories without budgets.
        for row in spending_rows:
            category_id = row["category_id"]

            if category_id not in category_data:
                category_data[category_id] = {
                    "category_name": row["category_name"],
                    "allocated_budget": ZERO,
                    "actual_spending": ZERO,
                    "has_budget": False,
                }

            category_data[category_id]["actual_spending"] += (
                Decimal(str(row["actual_spending"]))
            )

        categories: list[BudgetCategoryAnalysis] = []

        for category_id, values in category_data.items():
            allocated = values["allocated_budget"].quantize(CENT)
            spent = values["actual_spending"].quantize(CENT)
            remaining = (allocated - spent).quantize(CENT)

            utilization = (
                (spent / allocated * ONE_HUNDRED).quantize(
                    CENT,
                    rounding=ROUND_HALF_UP,
                )
                if allocated > ZERO
                else None
            )


            categories.append(
                BudgetCategoryAnalysis(
                    category_id=category_id,
                    category_name=values["category_name"],
                    allocated_budget=allocated,
                    actual_spending=spent,
                    remaining_budget=remaining,
                    utilization_percentage=utilization,
                    has_budget=values["has_budget"],
                    is_overspent=(
                        values["has_budget"] and spent > allocated
                    ),
                )
            )

        categories.sort(key=lambda item: item.category_name.lower())

        total_allocated = sum(
            (item.allocated_budget for item in categories),
            ZERO,
        ).quantize(CENT)

        total_spending = sum(
            (item.actual_spending for item in categories),
            ZERO,
        ).quantize(CENT)

        total_remaining = (
            total_allocated - total_spending
        ).quantize(CENT)

        total_utilization = (
            (total_spending / total_allocated * ONE_HUNDRED).quantize(
                CENT,
                rounding=ROUND_HALF_UP,
            )
            if total_allocated > ZERO
            else None
        )

        overspending = [
            item for item in categories if item.is_overspent
        ]

        return BudgetAnalysisResponse(
            start_date=start_date,
            end_date=end_date,
            total_allocated_budget=total_allocated,
            total_actual_spending=total_spending,
            total_remaining_budget=total_remaining,
            utilization_percentage=total_utilization,
            overspending_categories=overspending,
            categories=categories,
        )
