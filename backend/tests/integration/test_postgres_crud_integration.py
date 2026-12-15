from datetime import UTC, datetime
from decimal import Decimal
import io
import os
from pathlib import Path
import tempfile
from uuid import uuid4

from fastapi import UploadFile
import psycopg
import pytest
from starlette.datastructures import Headers

from app.core.config import settings
from app.modules.accounts.request_schema import AccountCreateRequest
from app.modules.accounts.service import AccountService
from app.modules.categories.request_schema import CategoryCreateRequest
from app.modules.categories.service import CategoryService
from app.modules.statements.schema import (
    StatementUploadFilterParams,
    StatementUploadStatusUpdate,
)
from app.modules.statements.service import LocalStatementStorage, StatementService
from app.modules.transactions.request_schema import (
    TransactionCreateRequest,
    TransactionFilterParams,
)
from app.modules.transactions.service import TransactionService
from app.schemas.enums import (
    AccountType,
    CategoryTransactionType,
    StatementUploadStatus,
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
            conn.execute("DELETE FROM statement_uploads WHERE user_id = %s", (user_id,))
            conn.execute("DELETE FROM transactions WHERE user_id = %s", (user_id,))
            conn.execute(
                "DELETE FROM transaction_categories WHERE user_id = %s", (user_id,)
            )
            conn.execute("DELETE FROM accounts WHERE user_id = %s", (user_id,))
            conn.execute("DELETE FROM audit_logs WHERE actor_user_id = %s", (user_id,))
            conn.execute("DELETE FROM authentication_events WHERE user_id = %s", (user_id,))
            conn.execute("DELETE FROM users WHERE id = %s", (user_id,))
            conn.commit()


def test_postgres_statement_upload_metadata_and_status_lifecycle() -> None:
    """End-to-end PostgreSQL verification for statement upload, FK link, retrieval, and status."""
    user_id = uuid4()
    account_service = AccountService()

    with (
        tempfile.TemporaryDirectory() as tmp_dir,
        psycopg.connect(settings.database_url.get_secret_value()) as conn,
    ):
        statement_service = StatementService(
            storage=LocalStatementStorage(base_dir=Path(tmp_dir))
        )
        try:
            conn.execute(
                """
                INSERT INTO users (id, full_name, email, password_hash)
                VALUES (%s, %s, %s, %s)
                """,
                (user_id, "Statement User", f"{user_id}@example.com", "hashed"),
            )
            conn.commit()

            account = account_service.create_account(
                conn,
                user_id,
                AccountCreateRequest(name="ICICI Bank", account_type=AccountType.BANK),
            )
            upload_file = UploadFile(
                file=io.BytesIO(b"date,amount\n2026-12-01,500.00\n"),
                filename="icici.csv",
                headers=Headers({"content-type": "text/csv"}),
            )
            created = statement_service.upload_statement(
                conn,
                user_id,
                upload_file,
                account_id=account.id,
            )
            assert created.account_id == account.id
            assert created.upload_status == StatementUploadStatus.VALIDATED

            fetched = statement_service.get_statement_upload(conn, user_id, created.id)
            assert fetched.id == created.id
            assert fetched.account_id == account.id

            listed = statement_service.list_statement_uploads(
                conn,
                user_id,
                StatementUploadFilterParams(account_id=account.id),
                PaginationParams(),
            )
            assert listed.total == 1

            updated = statement_service.update_upload_status(
                conn,
                user_id,
                created.id,
                StatementUploadStatusUpdate(
                    upload_status=StatementUploadStatus.PROCESSING
                ),
            )
            assert updated.upload_status == StatementUploadStatus.PROCESSING
        finally:
            conn.rollback()
            conn.execute("DELETE FROM statement_uploads WHERE user_id = %s", (user_id,))
            conn.execute("DELETE FROM accounts WHERE user_id = %s", (user_id,))
            conn.execute("DELETE FROM audit_logs WHERE actor_user_id = %s", (user_id,))
            conn.execute("DELETE FROM authentication_events WHERE user_id = %s", (user_id,))
            conn.execute("DELETE FROM users WHERE id = %s", (user_id,))
            conn.commit()
