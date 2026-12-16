from fastapi import APIRouter

from app.modules.accounts.router import router as accounts_router
from app.modules.advisor.router import router as advisor_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.budgets.router import router as budgets_router
from app.modules.categories.router import router as categories_router
from app.modules.goals.router import router as goals_router
from app.modules.investments.router import router as investment_router
from app.modules.orchestration.router import router as orchestration_router
from app.modules.statements.router import router as statements_router
from app.modules.transactions.router import router as transactions_router
from app.modules.users.router import admin_router, users_router
from app.observability.router import monitoring_router
from app.modules.recurring_transactions.router import router as recurring_transactions_router
# Central router for all API v1 modules.
api_router = APIRouter()
api_router.include_router(auth_router)
api_router.include_router(audit_router)
api_router.include_router(users_router)
api_router.include_router(admin_router)
api_router.include_router(accounts_router)
api_router.include_router(categories_router)
api_router.include_router(statements_router)
api_router.include_router(transactions_router)
api_router.include_router(budgets_router)
api_router.include_router(goals_router)
api_router.include_router(advisor_router)
api_router.include_router(investment_router)
api_router.include_router(orchestration_router)
api_router.include_router(monitoring_router)
api_router.include_router(recurring_transactions_router)