import os
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest

from app.core.config import settings
from app.modules.accounts.request_schema import AccountCreateRequest
from app.modules.accounts.service import AccountService
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.service import CategoryService
from app.modules.transactions.request_schema import (
    TransactionCreateRequest,
    TransactionFilterParams,
)
from app.modules.transactions.service import TransactionService
from app.schemas.enums import (
    AccountType,
    CategoryTransactionType,
    TransactionSource,
    TransactionType,
)
from app.schemas.pagination import PaginationParams

pytestmark = pytest.mark.skipif(
    os.getenv("LEDGERMIND_RUN_DB_TESTS") != "1",
    reason="Requires live PostgreSQL test DB and applied LM-03 migrations.",
)


def test_postgres_account_category_transaction_lifecycle() -> None:
    """End-to-end PostgreSQL verification once LM-03 migrations are applied."""
    user_id = uuid4()
    account_service = AccountService()
    category_service = CategoryService()
    transaction_service = TransactionService()

    with psycopg.connect(settings.database_url.get_secret_value()) as conn:
        try:
            conn.execute(
                """
                INSERT INTO users (id, full_name, email, password_hash)
                VALUES (%s, %s, %s, %s)
                """,
                (user_id, "Test User", f"{user_id}@example.com", "hashed"),
            )
            conn.commit()

            account = account_service.create_account(
                conn,
                user_id,
                AccountCreateRequest(name="Test Bank", account_type=AccountType.BANK),
            )
            category = category_service.create_category(
                conn,
                user_id,
                CategoryCreateRequest(
                    name="Test Food",
                    transaction_type=CategoryTransactionType.DEBIT,
                ),
            )
            tx = transaction_service.create_transaction(
                conn,
                user_id,
                TransactionCreateRequest(
                    account_id=account.id,
                    category_id=category.id,
                    amount=Decimal("100.00"),
                    transaction_type=TransactionType.DEBIT,
                    transaction_date=datetime.now(UTC),
                    source=TransactionSource.MANUAL,
                ),
            )
            listed = transaction_service.list_transactions(
                conn,
                user_id,
                TransactionFilterParams(account_id=account.id),
                PaginationParams(),
            )
            assert listed.total == 1
            assert listed.items[0].id == tx.id

            transaction_service.delete_transaction(conn, user_id, tx.id)
            category_service.delete_category(conn, user_id, category.id)
            account_service.delete_account(conn, user_id, account.id)
        finally:
            conn.rollback()
            conn.execute("DELETE FROM transactions WHERE user_id = %s", (user_id,))
            conn.execute(
                "DELETE FROM transaction_categories WHERE user_id = %s", (user_id,)
            )
            conn.execute("DELETE FROM accounts WHERE user_id = %s", (user_id,))
            conn.execute("DELETE FROM users WHERE id = %s", (user_id,))
            conn.commit()
