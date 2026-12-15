
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest

from app.core.exceptions import BusinessValidationError
from app.modules.statements.service import StatementService
from app.schemas.enums import StatementUploadStatus
from tests.modules.conftest import FakeConnection


def _build_service():
    repository = Mock()
    storage = Mock()
    processing_log_repo = Mock()

    service = StatementService(
        repository=repository,
        storage=storage,
    )
    service._processing_log_repo = processing_log_repo

    user_id = uuid4()
    statement_id = uuid4()

    repository.get_processing_record_by_id_and_user.return_value = {
        "id": statement_id,
        "user_id": user_id,
        "file_name": "statement.csv",
        "file_type": "CSV",
        "file_path": f"{user_id}/{statement_id}.csv",
        "upload_status": "VALIDATED",
    }

    repository.update_status.return_value = {"id": statement_id}
    storage.read.return_value = b"date,description,amount\n2026-12-01,Salary,50000\n"

    processing_log_repo.create_stage_log.side_effect = [101, 102]

    return (
        service,
        repository,
        storage,
        processing_log_repo,
        FakeConnection(),
        user_id,
        statement_id,
    )


def test_process_statement_success():
    (
        service,
        repository,
        storage,
        log_repo,
        conn,
        user_id,
        statement_id,
    ) = _build_service()

    raw_rows = [Mock()]
    expected_result = Mock()
    expected_result.total_rows = 1
    expected_result.successful_rows = 1
    expected_result.failed_rows = 0

    with (
        patch(
            "app.modules.statements.service.extract_statement_rows",
            return_value=raw_rows,
        ),
        patch(
            "app.modules.statements.service.normalize_statement_rows",
            return_value=expected_result,
        ),
    ):
        result = service.process_statement(conn, user_id, statement_id)

    assert result is expected_result

    repository.update_status.assert_called_once_with(
        conn,
        statement_id,
        user_id,
        StatementUploadStatus.PROCESSING,
    )

    assert log_repo.create_stage_log.call_count == 2
    assert log_repo.complete_stage_log.call_count == 2
    assert conn.committed == 5
    assert conn.rolled_back == 0


def test_process_statement_extraction_failure():
    (
        service,
        repository,
        _storage,
        log_repo,
        conn,
        user_id,
        statement_id,
    ) = _build_service()

    with (
        patch(
            "app.modules.statements.service.extract_statement_rows",
            side_effect=ValueError("Invalid CSV"),
        ),
        pytest.raises(BusinessValidationError),
    ):
        service.process_statement(conn, user_id, statement_id)

    # The extraction log must be marked as failed.
    log_repo.complete_stage_log.assert_called_once()
    assert log_repo.complete_stage_log.call_args.kwargs["status"] == "failed"

    # The upload must be marked as failed.
    assert repository.update_status.call_count == 2
    assert (
        repository.update_status.call_args_list[-1].args[3]
        == StatementUploadStatus.FAILED
    )

    assert conn.rolled_back == 1


def test_process_statement_normalization_failure():
    (
        service,
        repository,
        _storage,
        log_repo,
        conn,
        user_id,
        statement_id,
    ) = _build_service()

    with (
        patch(
            "app.modules.statements.service.extract_statement_rows",
            return_value=[Mock()],
        ),
        patch(
            "app.modules.statements.service.normalize_statement_rows",
            side_effect=ValueError("Invalid transaction data"),
        ),
        pytest.raises(BusinessValidationError),
    ):
        service.process_statement(conn, user_id, statement_id)

    # Both stages must have been created.
    assert log_repo.create_stage_log.call_count == 2

    # Extraction completed; normalization failed.
    assert log_repo.complete_stage_log.call_count == 2
    assert log_repo.complete_stage_log.call_args_list[0].kwargs["status"] == "completed"
    assert log_repo.complete_stage_log.call_args_list[1].kwargs["status"] == "failed"

    # Upload status must become FAILED.
    assert repository.update_status.call_count == 2
    assert (
        repository.update_status.call_args_list[-1].args[3]
        == StatementUploadStatus.FAILED
    )


def test_process_statement_rejects_unvalidated_upload():
    (
        service,
        repository,
        _storage,
        _log_repo,
        conn,
        user_id,
        statement_id,
    ) = _build_service()

    repository.get_processing_record_by_id_and_user.return_value[
        "upload_status"
    ] = "UPLOADED"

    with pytest.raises(BusinessValidationError):
        service.process_statement(conn, user_id, statement_id)

    repository.update_status.assert_not_called()
    assert conn.committed == 0