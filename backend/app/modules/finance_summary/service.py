
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

import psycopg
from psycopg import Connection

from app.core.db_helpers import map_psycopg_error
from app.core.exceptions import AppError, BusinessValidationError

from app.modules.budgets.analysis_service import BudgetAnalysisService
from app.modules.goals.service import GoalService

from app.modules.financial_summary.repository import (
    FinancialSummaryRepository,
)
from app.modules.financial_summary.schema import (
    CategorySpendingSummary,
    FinancialSummaryResponse,
)


CENT = Decimal("0.01")
ZERO = Decimal("0.00")
ONE_HUNDRED = Decimal("100.00")
GOAL_PAGE_SIZE = 100
TOP_CATEGORY_LIMIT = 5


class FinancialSummaryService:
    """Generate consolidated financial summaries for a user."""

    def __init__(
        self,
        repository: FinancialSummaryRepository | None = None,
        budget_service: BudgetAnalysisService | None = None,
        goal_service: GoalService | None = None,
    ) -> None:
        self._repo = repository or FinancialSummaryRepository()
        self._budget_service = budget_service or BudgetAnalysisService()
        self._goal_service = goal_service or GoalService()

    def generate_summary(
        self,
        conn: Connection,
        user_id: UUID,
        start_date: date,
        end_date: date,
    ) -> FinancialSummaryResponse:
        """Generate a consolidated financial summary."""

        if end_date < start_date:
            raise BusinessValidationError(
                "end_date cannot be earlier than start_date"
            )

        try:
            # 1. Retrieve income and expense totals.
            totals = self._repo.get_income_and_expenses(
                conn,
                user_id,
                start_date,
                end_date,
            )

            total_income = Decimal(
                str(totals["total_income"])
            ).quantize(CENT)

            total_expenses = Decimal(
                str(totals["total_expenses"])
            ).quantize(CENT)

            # 2. Calculate net savings.
            net_savings = (
                total_income - total_expenses
            ).quantize(CENT)

            # 3. Retrieve category-wise spending.
            spending_rows = self._repo.get_category_wise_spending(
                conn,
                user_id,
                start_date,
                end_date,
            )

            category_summaries = []

            for row in spending_rows:
                category_spending = Decimal(
                    str(row["total_spending"])
                ).quantize(CENT)

                percentage = (
                    (
                        category_spending
                        / total_expenses
                        * ONE_HUNDRED
                    ).quantize(
                        CENT,
                        rounding=ROUND_HALF_UP,
                    )
                    if total_expenses > ZERO
                    else ZERO
                )

                category_summaries.append(
                    CategorySpendingSummary(
                        category_id=row["category_id"],
                        category_name=row["category_name"],
                        total_spending=category_spending,
                        percentage_of_total=percentage,
                    )
                )

            # 4. Identify the five largest spending categories.
            major_categories = sorted(
                category_summaries,
                key=lambda item: item.total_spending,
                reverse=True,
            )[:TOP_CATEGORY_LIMIT]

            # 5. Reuse LM-29 budget analysis.
            budget_summary = self._budget_service.analyze(
                conn,
                user_id,
                start_date,
                end_date,
            )

            # 6. Retrieve all financial goals using pagination.
            # GoalService calculates contribution and progress fields.
            goal_progress = []
            offset = 0

            while True:
                goal_page = self._goal_service.list_goals(
                    conn,
                    user_id,
                    limit=GOAL_PAGE_SIZE,
                    offset=offset,
                )

                goal_progress.extend(goal_page)

                if len(goal_page) < GOAL_PAGE_SIZE:
                    break

                offset += GOAL_PAGE_SIZE

            # 7. Build the consolidated response.
            return FinancialSummaryResponse(
                start_date=start_date,
                end_date=end_date,
                total_income=total_income,
                total_expenses=total_expenses,
                net_savings=net_savings,
                category_wise_spending=category_summaries,
                major_spending_categories=major_categories,
                budget_summary=budget_summary,
                goal_progress=goal_progress,
            )

        except AppError:
            raise

        except psycopg.Error as exc:
            raise map_psycopg_error(exc) from None
