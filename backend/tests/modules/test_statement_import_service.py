
from datetime import UTC, date, datetime
from decimal import Decimal
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest

from app.core.exceptions import ResourceNotFoundError
from app.modules.statements.parser.schemas import (
    ExtractedTransaction,
    StatementParseResult,
)
from app.modules.statements.schema import StatementImportRequest
from app.modules.statements.service import StatementService
from app.schemas.enums import (
    StatementFileType,
    StatementUploadStatus,
    TransactionType,
)
from tests.modules.conftest import FakeConnection


def _build_import_service(
    *,
    transactions=None,
    failed_rows=0,
    total_rows=None,
    account_id=None,
):
    repository = Mock()
    storage = Mock()
    log_repo = Mock()
    transaction_repo = Mock()

    service = StatementService(
        repository=repository,
        storage=storage,
    )
    service._processing_log_repo = log_repo
    service._transaction_repo = transaction_repo
    service._validate_owned_account = Mock()

    user_id = uuid4()
    statement_id = uuid4()
    account_id = account_id or uuid4()

    statement = {
        "id": statement_id,
        "user_id": user_id,
        "account_id": account_id,
        "file_name": "statement.csv",
        "file_type": "CSV",
        "file_path": f"{user_id}/{statement_id}.csv",
        "upload_status": "VALIDATED",
    }

    repository.get_processing_record_by_id_and_user.return_value = statement
    repository.update_status.return_value = {"id": statement_id}

    storage.read.return_value = b"date,description,amount\n"

    log_repo.create_stage_log.side_effect = [101, 102]

    parsed_transactions = transactions or []

    result = StatementParseResult(
        file_type=StatementFileType.CSV,
        total_rows=(
            total_rows
            if total_rows is not None
            else len(parsed_transactions) + failed_rows
        ),
        successful_rows=len(parsed_transactions),
        failed_rows=failed_rows,
        transactions=parsed_transactions,
    )

    transaction_repo.count_by_statement.return_value = 0

    return (
        service,
        repository,
        storage,
        log_repo,
        transaction_repo,
        FakeConnection(),
        user_id,
        statement_id,
        account_id,
        result,
    )


def _valid_transaction(
    *,
    amount=Decimal("250.00"),
    description="Coffee Shop",
):
    return ExtractedTransaction(
        row_number=1,
        transaction_date=date(2026, 12, 1),
        description=description,
        amount=amount,
        transaction_type=TransactionType.DEBIT,
    )


def test_import_statement_successfully_imports_transactions():
    item = _valid_transaction()

    (
        service,
        repository,
        storage,
        log_repo,
        transaction_repo,
        conn,
        user_id,
        statement_id,
        account_id,
        result,
    ) = _build_import_service(
        transactions=[item],
    )

    transaction_repo.duplicate_exists.return_value = False
    transaction_repo.count_by_statement.return_value = 1

    with (
        patch(
            "app.modules.statements.service.extract_statement_rows",
            return_value=[Mock()],
        ),
        patch(
            "app.modules.statements.service.normalize_statement_rows",
            return_value=result,
        ),
    ):
        response = service.import_statement(
            conn,
            user_id,
            statement_id,
            StatementImportRequest(),
        )

    assert response.upload_status == StatementUploadStatus.COMPLETED
    assert response.imported_rows == 1
    assert response.duplicate_rows == 0
    assert response.failed_rows == 0

    transaction_repo.create.assert_called_once()
    repository.update_status.assert_called()
    assert log_repo.create_stage_log.call_count == 2
    assert log_repo.complete_stage_log.call_count == 2
    assert conn.rolled_back == 0
    assert conn.committed >= 1


def test_import_statement_skips_duplicate_transactions():
    first = _valid_transaction()
    second = _valid_transaction(
        amount=Decimal("500.00"),
        description="Grocery Store",
    )

    (
        service,
        _repository,
        _storage,
        _log_repo,
        transaction_repo,
        conn,
        user_id,
        statement_id,
        _account_id,
        result,
    ) = _build_import_service(
        transactions=[first, second],
    )

    transaction_repo.duplicate_exists.side_effect = [True, False]
    transaction_repo.count_by_statement.return_value = 1

    with (
        patch(
            "app.modules.statements.service.extract_statement_rows",
            return_value=[Mock(), Mock()],
        ),
        patch(
            "app.modules.statements.service.normalize_statement_rows",
            return_value=result,
        ),
    ):
        response = service.import_statement(
            conn,
            user_id,
            statement_id,
            StatementImportRequest(),
        )

    assert response.upload_status == StatementUploadStatus.COMPLETED
    assert response.imported_rows == 1
    assert response.duplicate_rows == 1

    transaction_repo.create.assert_called_once()
    assert transaction_repo.duplicate_exists.call_count == 2


def test_import_statement_retry_does_not_insert_existing_transaction_again():
    item = _valid_transaction()

    (
        service,
        repository,
        _storage,
        log_repo,
        transaction_repo,
        conn,
        user_id,
        statement_id,
        _account_id,
        result,
    ) = _build_import_service(
        transactions=[item],
        failed_rows=1,
    )

    # First attempt imports the transaction.
    # Second attempt detects that transaction as a duplicate.
    transaction_repo.duplicate_exists.side_effect = [False, True]
    transaction_repo.count_by_statement.return_value = 1

    partially_completed_statement = {
        "id": statement_id,
        "user_id": user_id,
        "account_id": service._repo.get_processing_record_by_id_and_user.return_value[
            "account_id"
        ],
        "file_name": "statement.csv",
        "file_type": "CSV",
        "file_path": f"{user_id}/{statement_id}.csv",
        "upload_status": "PARTIALLY_COMPLETED",
    }

    repository.get_processing_record_by_id_and_user.side_effect = [
        {
            **partially_completed_statement,
            "upload_status": "VALIDATED",
        },
        partially_completed_statement,
    ]

    log_repo.create_stage_log.side_effect = [101, 102, 103, 104]

    with (
        patch(
            "app.modules.statements.service.extract_statement_rows",
            return_value=[Mock()],
        ),
        patch(
            "app.modules.statements.service.normalize_statement_rows",
            return_value=result,
        ),
    ):
        first_response = service.import_statement(
            conn,
            user_id,
            statement_id,
            StatementImportRequest(),
        )

        second_response = service.import_statement(
            conn,
            user_id,
            statement_id,
            StatementImportRequest(),
        )

    assert first_response.upload_status == StatementUploadStatus.PARTIALLY_COMPLETED
    assert second_response.upload_status == StatementUploadStatus.PARTIALLY_COMPLETED

    assert first_response.imported_rows == 1
    assert second_response.imported_rows == 0
    assert second_response.duplicate_rows == 1

    # The transaction must only be inserted once across both attempts.
    transaction_repo.create.assert_called_once()


def test_import_statement_returns_partially_completed_when_rows_fail():
    item = _valid_transaction()

    (
        service,
        _repository,
        _storage,
        _log_repo,
        transaction_repo,
        conn,
        user_id,
        statement_id,
        _account_id,
        result,
    ) = _build_import_service(
        transactions=[item],
        failed_rows=2,
        total_rows=3,
    )

    transaction_repo.duplicate_exists.return_value = False
    transaction_repo.count_by_statement.return_value = 1

    with (
        patch(
            "app.modules.statements.service.extract_statement_rows",
            return_value=[Mock(), Mock(), Mock()],
        ),
        patch(
            "app.modules.statements.service.normalize_statement_rows",
            return_value=result,
        ),
    ):
        response = service.import_statement(
            conn,
            user_id,
            statement_id,
            StatementImportRequest(),
        )

    assert response.upload_status == StatementUploadStatus.PARTIALLY_COMPLETED
    assert response.imported_rows == 1
    assert response.failed_rows == 2

    transaction_repo.create.assert_called_once()


def test_import_statement_fails_when_no_transactions_are_imported():
    (
        service,
        repository,
        _storage,
        _log_repo,
        transaction_repo,
        conn,
        user_id,
        statement_id,
        _account_id,
        result,
    ) = _build_import_service(
        transactions=[],
        failed_rows=0,
        total_rows=0,
    )

    transaction_repo.count_by_statement.return_value = 0

    with (
        patch(
            "app.modules.statements.service.extract_statement_rows",
            return_value=[],
        ),
        patch(
            "app.modules.statements.service.normalize_statement_rows",
            return_value=result,
        ),
    ):
        response = service.import_statement(
            conn,
            user_id,
            statement_id,
            StatementImportRequest(),
        )

    assert response.upload_status == StatementUploadStatus.FAILED
    assert response.imported_rows == 0
    assert response.duplicate_rows == 0
    assert response.failed_rows == 0

    transaction_repo.create.assert_not_called()

    repository.update_status.assert_called_with(
        conn,
        statement_id,
        user_id,
        StatementUploadStatus.FAILED,
        total_transactions=0,
    )


def test_import_statement_rejects_unowned_account():
    (
        service,
        repository,
        _storage,
        _log_repo,
        _transaction_repo,
        conn,
        user_id,
        statement_id,
        account_id,
        _result,
    ) = _build_import_service()

    service._validate_owned_account.side_effect = ResourceNotFoundError(
        "Account not found."
    )

    with pytest.raises(ResourceNotFoundError):
        service.import_statement(
            conn,
            user_id,
            statement_id,
            StatementImportRequest(),
        )

    service._validate_owned_account.assert_called_once_with(
        conn,
        user_id,
        account_id,
    )

    repository.update_status.assert_not_called()
    assert conn.committed == 0