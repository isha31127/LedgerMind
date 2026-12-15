
from uuid import uuid4

from app.modules.statements.processing_log_repository import (
    StatementProcessingLogRepository,
)
from tests.modules.conftest import FakeConnection


def test_create_stage_log_returns_log_id():
    log_id = uuid4()
    conn = FakeConnection(side_effects=[{"id": log_id}])
    repository = StatementProcessingLogRepository()

    result = repository.create_stage_log(
        conn,
        uuid4(),
        "extraction",
    )

    assert result == log_id
    assert conn.executed[0].params[1:] == (
        "extraction",
        "processing",
    )


def test_complete_stage_log_updates_counts():
    log_id = uuid4()
    conn = FakeConnection(side_effects=[{"id": log_id}])
    repository = StatementProcessingLogRepository()

    repository.complete_stage_log(
        conn,
        log_id,
        status="completed",
        total_records=10,
        successful_records=8,
        failed_records=2,
    )

    assert conn.executed[0].params == (
        "completed",
        10,
        8,
        2,
        None,
        log_id,
    )


def test_complete_stage_log_with_error_message():
    log_id = uuid4()
    conn = FakeConnection(side_effects=[{"id": log_id}])
    repository = StatementProcessingLogRepository()

    repository.complete_stage_log(
        conn,
        log_id,
        status="failed",
        total_records=0,
        successful_records=0,
        failed_records=0,
        error_message="Statement extraction failed.",
    )

    assert conn.executed[0].params[0] == "failed"
    assert conn.executed[0].params[4] == (
        "Statement extraction failed."
    )