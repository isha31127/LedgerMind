from datetime import UTC, date, datetime
from decimal import Decimal
import os
from typing import Any
from uuid import UUID, uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql://test_user:test_pass@localhost:5432/ledgermind_test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "test-jwt-secret-key-at-least-32-bytes-long",
)

from app.core.authorization import ROLE_PERMISSIONS, RoleName
from app.core.exceptions import register_exception_handlers
from app.core.security import create_access_token
from app.db.connection import get_db_connection
from app.modules.accounts.router import router as accounts_router
from app.modules.budgets.router import router as budgets_router
from app.modules.goals.router import router as goals_router
from app.modules.transactions.router import router as transactions_router
from app.modules.users.router import users_router


class MultiUserCursor:
    """In-memory SQL cursor enforcing parameterized user_id predicates across resources."""

    def __init__(self, store: "MultiUserConnection") -> None:
        self._store = store
        self._one: dict[str, Any] | None = None
        self._many: list[dict[str, Any]] = []
        self._rowcount: int = 0

    def __enter__(self) -> "MultiUserCursor":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        return None

    def execute(self, query: Any, params: tuple[Any, ...] = ()) -> None:
        sql_text = " ".join(str(query).split())
        self._one = None
        self._many = []
        self._rowcount = 0

        # Auth & RBAC lookups
        if "FROM users WHERE id = %s" in sql_text:
            self._one = self._store.users.get(params[0])
            return

        if "FROM user_roles AS ur" in sql_text:
            user_id = params[0]
            roles = self._store.user_roles.get(user_id, set())
            self._many = [
                {"role_name": role.value, "permission_name": perm.value}
                for role in roles
                for perm in ROLE_PERMISSIONS[role]
            ]
            return

        # Categories validation for budgets and transactions
        if "FROM transaction_categories" in sql_text:
            cat_id = params[0]
            user_id = params[1] if len(params) > 1 else None
            cat = self._store.categories.get(cat_id)
            if cat and (cat["is_system"] or cat["user_id"] == user_id):
                self._one = cat
            return

        # Accounts
        if sql_text.startswith("INSERT INTO accounts"):
            acc_id, user_id, name, account_type, balance, currency = params
            row = {
                "id": acc_id,
                "user_id": user_id,
                "name": name,
                "account_type": account_type,
                "balance": Decimal(str(balance)),
                "currency": currency,
                "created_at": datetime.now(UTC),
            }
            self._store.accounts[acc_id] = row
            self._one = row
            return

        if "SELECT COUNT(*) AS total FROM accounts WHERE user_id = %s" in sql_text:
            matches = [a for a in self._store.accounts.values() if a["user_id"] == params[0]]
            self._one = {"total": len(matches)}
            return

        if "FROM accounts WHERE id = %s AND user_id = %s" in sql_text:
            acc_id, user_id = params
            acc = self._store.accounts.get(acc_id)
            self._one = acc if acc and acc["user_id"] == user_id else None
            return

        if "UPDATE accounts SET" in sql_text:
            # Build updates dynamically: params end with (account_id, user_id)
            acc_id, user_id = params[-2], params[-1]
            acc = self._store.accounts.get(acc_id)
            if acc and acc["user_id"] == user_id:
                updated = {**acc, "name": params[0]}
                self._store.accounts[acc_id] = updated
                self._one = updated
            return

        if sql_text.startswith("DELETE FROM accounts WHERE id = %s AND user_id = %s"):
            acc_id, user_id = params
            acc = self._store.accounts.get(acc_id)
            if acc and acc["user_id"] == user_id:
                del self._store.accounts[acc_id]
                self._rowcount = 1
            return

        # Transactions
        if sql_text.startswith("INSERT INTO transactions"):
            (
                tx_id,
                user_id,
                account_id,
                statement_id,
                category_id,
                amount,
                transaction_type,
                merchant,
                description,
                transaction_date,
                source,
            ) = params
            row = {
                "id": tx_id,
                "user_id": user_id,
                "account_id": account_id,
                "statement_id": statement_id,
                "category_id": category_id,
                "amount": Decimal(str(amount)),
                "transaction_type": transaction_type,
                "merchant": merchant,
                "description": description,
                "transaction_date": transaction_date,
                "source": source,
                "created_at": datetime.now(UTC),
            }
            self._store.transactions[tx_id] = row
            self._one = row
            return

        if "FROM transactions WHERE id = %s AND user_id = %s" in sql_text:
            tx_id, user_id = params
            tx = self._store.transactions.get(tx_id)
            self._one = tx if tx and tx["user_id"] == user_id else None
            return

        if "UPDATE transactions SET" in sql_text:
            tx_id, user_id = params[-2], params[-1]
            tx = self._store.transactions.get(tx_id)
            if tx and tx["user_id"] == user_id:
                updated = {**tx, "amount": Decimal(str(params[0]))}
                self._store.transactions[tx_id] = updated
                self._one = updated
            return

        if sql_text.startswith("DELETE FROM transactions WHERE id = %s AND user_id = %s"):
            tx_id, user_id = params
            tx = self._store.transactions.get(tx_id)
            if tx and tx["user_id"] == user_id:
                del self._store.transactions[tx_id]
                self._rowcount = 1
            return

        # Budgets
        if "pg_advisory_xact_lock" in sql_text:
            self._one = {"locked": True}
            return

        if "FROM budgets WHERE user_id = %s AND category_id = %s" in sql_text:
            self._one = None
            return

        if sql_text.startswith("INSERT INTO budgets"):
            (
                budget_id,
                user_id,
                category_id,
                limit_amount,
                period,
                start_date,
                end_date,
                alert_threshold,
            ) = params
            row = {
                "id": budget_id,
                "user_id": user_id,
                "category_id": category_id,
                "limit_amount": Decimal(str(limit_amount)),
                "period": period,
                "start_date": start_date,
                "end_date": end_date,
                "alert_threshold": Decimal(str(alert_threshold)),
                "created_at": datetime.now(UTC),
            }
            self._store.budgets[budget_id] = row
            self._one = row
            return

        if "FROM budgets WHERE id = %s AND user_id = %s" in sql_text:
            budget_id, user_id = params
            budget = self._store.budgets.get(budget_id)
            self._one = budget if budget and budget["user_id"] == user_id else None
            return

        if "UPDATE budgets SET" in sql_text:
            budget_id, user_id = params[-2], params[-1]
            budget = self._store.budgets.get(budget_id)
            if budget and budget["user_id"] == user_id:
                updated = {**budget, "limit_amount": Decimal(str(params[0]))}
                self._store.budgets[budget_id] = updated
                self._one = updated
            return

        if sql_text.startswith("DELETE FROM budgets WHERE id = %s AND user_id = %s"):
            budget_id, user_id = params
            budget = self._store.budgets.get(budget_id)
            if budget and budget["user_id"] == user_id:
                del self._store.budgets[budget_id]
                self._rowcount = 1
            return

        # Financial Goals & Contributions
        if sql_text.startswith("INSERT INTO financial_goals"):
            (
                goal_id,
                user_id,
                title,
                description,
                target_amount,
                monthly_contribution,
                target_date,
                priority,
                status,
            ) = params
            row = {
                "id": goal_id,
                "user_id": user_id,
                "title": title,
                "description": description,
                "target_amount": Decimal(str(target_amount)),
                "current_amount": Decimal("0.00"),
                "monthly_contribution": Decimal(str(monthly_contribution)),
                "target_date": target_date,
                "priority": priority,
                "status": status,
                "created_at": datetime.now(UTC),
            }
            self._store.goals[goal_id] = row
            self._one = row
            return

        if "FROM financial_goals WHERE id = %s AND user_id = %s" in sql_text:
            goal_id, user_id = params
            goal = self._store.goals.get(goal_id)
            self._one = goal if goal and goal["user_id"] == user_id else None
            return

        if "SELECT COALESCE(SUM(amount), 0) AS total_contributed FROM goal_contributions" in sql_text:
            self._one = {"total_contributed": Decimal("0.00")}
            return

        if "SELECT COUNT(*) AS total FROM goal_contributions" in sql_text:
            self._one = {"total": 0}
            return

        if "UPDATE financial_goals SET" in sql_text:
            goal_id, user_id = params[-2], params[-1]
            goal = self._store.goals.get(goal_id)
            if goal and goal["user_id"] == user_id:
                updated = {**goal, "title": params[0]}
                self._store.goals[goal_id] = updated
                self._one = updated
            return

        if sql_text.startswith("DELETE FROM financial_goals AS g"):
            goal_id, user_id = params
            goal = self._store.goals.get(goal_id)
            if goal and goal["user_id"] == user_id:
                del self._store.goals[goal_id]
                self._rowcount = 1
            return

    @property
    def rowcount(self) -> int:
        return self._rowcount

    def fetchone(self) -> dict[str, Any] | None:
        return self._one

    def fetchall(self) -> list[dict[str, Any]]:
        return self._many


class MultiUserConnection:
    """In-memory multi-user store backing parameterized SQL queries for IDOR tests."""

    def __init__(self, user_a: dict[str, Any], user_b: dict[str, Any], sys_cat: dict[str, Any]) -> None:
        self.users: dict[UUID, dict[str, Any]] = {
            user_a["id"]: user_a,
            user_b["id"]: user_b,
        }
        self.user_roles: dict[UUID, set[RoleName]] = {
            user_a["id"]: {RoleName.USER},
            user_b["id"]: {RoleName.USER},
        }
        self.categories: dict[UUID, dict[str, Any]] = {sys_cat["id"]: sys_cat}
        self.accounts: dict[UUID, dict[str, Any]] = {}
        self.transactions: dict[UUID, dict[str, Any]] = {}
        self.budgets: dict[UUID, dict[str, Any]] = {}
        self.goals: dict[UUID, dict[str, Any]] = {}
        self.committed = 0
        self.rolled_back = 0

    def cursor(self, row_factory: Any = None) -> MultiUserCursor:
        return MultiUserCursor(self)

    def commit(self) -> None:
        self.committed += 1

    def rollback(self) -> None:
        self.rolled_back += 1


def _build_resource_test_app(conn: MultiUserConnection) -> FastAPI:
    test_app = FastAPI()
    register_exception_handlers(test_app)
    for router in (
        users_router,
        accounts_router,
        transactions_router,
        budgets_router,
        goals_router,
    ):
        test_app.include_router(router, prefix="/api/v1")
    test_app.dependency_overrides[get_db_connection] = lambda: conn
    return test_app


def test_cross_user_isolation_and_owner_operations() -> None:
    user_a = {
        "id": uuid4(),
        "full_name": "Alice User",
        "email": "alice@example.com",
        "created_at": datetime.now(UTC),
    }
    user_b = {
        "id": uuid4(),
        "full_name": "Bob User",
        "email": "bob@example.com",
        "created_at": datetime.now(UTC),
    }
    sys_cat = {
        "id": uuid4(),
        "user_id": None,
        "name": "Groceries",
        "transaction_type": "debit",
        "is_system": True,
        "created_at": datetime.now(UTC),
    }

    conn = MultiUserConnection(user_a, user_b, sys_cat)
    app = _build_resource_test_app(conn)
    headers_a = {"Authorization": f"Bearer {create_access_token(user_a['id'])}"}
    headers_b = {"Authorization": f"Bearer {create_access_token(user_b['id'])}"}

    try:
        with TestClient(app) as client:
            # 1. Both users create accounts; spoofed user_id is rejected (422)
            spoof_acc = client.post(
                "/api/v1/accounts",
                headers=headers_a,
                json={"user_id": str(user_b["id"]), "name": "Spoof", "account_type": "bank"},
            )
            assert spoof_acc.status_code == 422

            acc_a = client.post(
                "/api/v1/accounts",
                headers=headers_a,
                json={"name": "Alice Bank", "account_type": "bank", "balance": "1000.00"},
            )
            acc_b = client.post(
                "/api/v1/accounts",
                headers=headers_b,
                json={"name": "Bob Bank", "account_type": "bank", "balance": "2000.00"},
            )
            assert acc_a.status_code == 201 and acc_a.json()["user_id"] == str(user_a["id"])
            assert acc_b.status_code == 201 and acc_b.json()["user_id"] == str(user_b["id"])

            acc_a_id = acc_a.json()["id"]
            acc_b_id = acc_b.json()["id"]

            # User A accesses own account (200), cannot access/modify/delete User B's account (404)
            assert client.get(f"/api/v1/accounts/{acc_a_id}", headers=headers_a).status_code == 200
            assert client.get(f"/api/v1/accounts/{acc_b_id}", headers=headers_a).status_code == 404
            assert (
                client.patch(
                    f"/api/v1/accounts/{acc_b_id}",
                    headers=headers_a,
                    json={"name": "Hacked"},
                ).status_code
                == 404
            )
            assert client.delete(f"/api/v1/accounts/{acc_b_id}", headers=headers_a).status_code == 404
            assert conn.accounts[UUID(acc_b_id)]["name"] == "Bob Bank"

            # 2. Transactions: User A cannot read/update/delete User B's transaction or use Bob's account
            tx_b = client.post(
                "/api/v1/transactions",
                headers=headers_b,
                json={
                    "account_id": acc_b_id,
                    "category_id": str(sys_cat["id"]),
                    "amount": "250.00",
                    "transaction_type": "debit",
                    "transaction_date": datetime.now(UTC).isoformat(),
                    "source": "manual",
                },
            )
            assert tx_b.status_code == 201
            tx_b_id = tx_b.json()["id"]

            assert client.get(f"/api/v1/transactions/{tx_b_id}", headers=headers_a).status_code == 404
            assert (
                client.patch(
                    f"/api/v1/transactions/{tx_b_id}",
                    headers=headers_a,
                    json={"amount": "1.00"},
                ).status_code
                == 404
            )
            assert client.delete(f"/api/v1/transactions/{tx_b_id}", headers=headers_a).status_code == 404
            assert (
                client.post(
                    "/api/v1/transactions",
                    headers=headers_a,
                    json={
                        "account_id": acc_b_id,
                        "amount": "10.00",
                        "transaction_type": "debit",
                        "transaction_date": datetime.now(UTC).isoformat(),
                        "source": "manual",
                    },
                ).status_code
                == 404
            )
            assert conn.transactions[UUID(tx_b_id)]["amount"] == Decimal("250.00")

            # 3. Budgets: User A cannot create for User B, nor read/update/delete User B's budget
            spoof_budget = client.post(
                "/api/v1/budgets",
                headers=headers_a,
                json={
                    "user_id": str(user_b["id"]),
                    "category_id": str(sys_cat["id"]),
                    "limit_amount": "500.00",
                    "period": "monthly",
                    "start_date": date.today().isoformat(),
                },
            )
            assert spoof_budget.status_code == 422

            budget_b = client.post(
                "/api/v1/budgets",
                headers=headers_b,
                json={
                    "category_id": str(sys_cat["id"]),
                    "limit_amount": "5000.00",
                    "period": "monthly",
                    "start_date": date.today().isoformat(),
                },
            )
            assert budget_b.status_code == 201
            budget_b_id = budget_b.json()["id"]

            assert client.get(f"/api/v1/budgets/{budget_b_id}", headers=headers_a).status_code == 404
            assert (
                client.patch(
                    f"/api/v1/budgets/{budget_b_id}",
                    headers=headers_a,
                    json={"limit_amount": "1.00"},
                ).status_code
                == 404
            )
            assert client.delete(f"/api/v1/budgets/{budget_b_id}", headers=headers_a).status_code == 404
            assert conn.budgets[UUID(budget_b_id)]["limit_amount"] == Decimal("5000.00")

            # 4. Financial Goals: User A cannot create for User B, nor read/update/delete/contribute to Bob's goal
            spoof_goal = client.post(
                "/api/v1/goals",
                headers=headers_a,
                json={
                    "user_id": str(user_b["id"]),
                    "title": "Spoof Goal",
                    "target_amount": "10000.00",
                    "priority": 1,
                },
            )
            assert spoof_goal.status_code == 422

            goal_a = client.post(
                "/api/v1/goals",
                headers=headers_a,
                json={"title": "Alice Emergency Fund", "target_amount": "10000.00", "priority": 1},
            )
            goal_b = client.post(
                "/api/v1/goals",
                headers=headers_b,
                json={"title": "Bob Vacation", "target_amount": "20000.00", "priority": 2},
            )
            assert goal_a.status_code == 201
            assert goal_b.status_code == 201
            goal_a_id = goal_a.json()["id"]
            goal_b_id = goal_b.json()["id"]

            assert client.get(f"/api/v1/goals/{goal_a_id}", headers=headers_a).status_code == 200
            assert client.get(f"/api/v1/goals/{goal_b_id}", headers=headers_a).status_code == 404
            assert (
                client.patch(
                    f"/api/v1/goals/{goal_b_id}",
                    headers=headers_a,
                    json={"title": "Stolen"},
                ).status_code
                == 404
            )
            assert (
                client.post(
                    f"/api/v1/goals/{goal_b_id}/contributions",
                    headers=headers_a,
                    json={
                        "amount": "100.00",
                        "contribution_date": datetime.now(UTC).isoformat(),
                    },
                ).status_code
                == 404
            )
            assert client.delete(f"/api/v1/goals/{goal_b_id}", headers=headers_a).status_code == 404
            assert conn.goals[UUID(goal_b_id)]["title"] == "Bob Vacation"
    finally:
        app.dependency_overrides.clear()
