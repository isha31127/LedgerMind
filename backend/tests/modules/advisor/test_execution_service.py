from datetime import datetime, timezone
from uuid import uuid4
from unittest.mock import MagicMock

import pytest

from app.modules.advisor import service, repository
from app.modules.advisor.schema import (
    AdvisorExecutionResponse,
    AdvisorExecutionListResponse,
)


@pytest.fixture
def mock_pool():
    """
    Mock PostgreSQL connection pool.
    """

    pool = MagicMock()
    connection = MagicMock()

    pool.connection.return_value.__enter__.return_value = connection

    return pool, connection


@pytest.fixture
def sample_execution():
    """
    Sample execution record matching agent_execution_logs.
    """

    return {
        "id": uuid4(),
        "user_id": uuid4(),
        "agent_name": "financial_advisor",
        "execution_type": "AGENT",
        "parent_execution_id": None,
        "status": "SUCCESS",
        "trace_id": "test-trace-123",
        "started_at": datetime.now(timezone.utc),
        "completed_at": datetime.now(timezone.utc),
        "duration_ms": 1200,
        "error_code": None,
        "error_message": None,
        "metadata": {"session_id": str(uuid4())},
    }


def test_get_execution_status_success(
    mock_pool,
    sample_execution,
    monkeypatch,
):
    pool, connection = mock_pool
    user_id = sample_execution["user_id"]
    execution_id = sample_execution["id"]

    def mock_get_execution(conn, execution_id, user_id):
        assert conn is connection
        assert execution_id == sample_execution["id"]
        assert user_id == sample_execution["user_id"]
        return sample_execution

    monkeypatch.setattr(
        repository,
        "get_execution",
        mock_get_execution,
    )

    result = service.get_execution_status(
        pool=pool,
        user_id=user_id,
        execution_id=execution_id,
    )

    assert isinstance(result, AdvisorExecutionResponse)
    assert result.id == execution_id
    assert result.user_id == user_id
    assert result.status == "SUCCESS"


def test_get_execution_status_not_found(
    mock_pool,
    monkeypatch,
):
    pool, connection = mock_pool

    monkeypatch.setattr(
        repository,
        "get_execution",
        lambda **kwargs: None,
    )

    result = service.get_execution_status(
        pool=pool,
        user_id=uuid4(),
        execution_id=uuid4(),
    )

    assert result is None


def test_list_user_executions(
    mock_pool,
    sample_execution,
    monkeypatch,
):
    pool, connection = mock_pool
    user_id = sample_execution["user_id"]

    monkeypatch.setattr(
        repository,
        "get_user_executions",
        lambda **kwargs: [sample_execution],
    )

    monkeypatch.setattr(
        repository,
        "count_user_executions",
        lambda **kwargs: 10,
    )

    result = service.list_user_executions(
        pool=pool,
        user_id=user_id,
        limit=5,
        offset=0,
    )

    assert isinstance(result, AdvisorExecutionListResponse)
    assert len(result.executions) == 1
    assert result.total == 10


def test_list_user_executions_empty(
    mock_pool,
    monkeypatch,
):
    pool, connection = mock_pool

    monkeypatch.setattr(
        repository,
        "get_user_executions",
        lambda **kwargs: [],
    )

    monkeypatch.setattr(
        repository,
        "count_user_executions",
        lambda **kwargs: 0,
    )

    result = service.list_user_executions(
        pool=pool,
        user_id=uuid4(),
    )

    assert result.executions == []
    assert result.total == 0


def test_get_trace_executions(
    mock_pool,
    sample_execution,
    monkeypatch,
):
    pool, connection = mock_pool

    monkeypatch.setattr(
        repository,
        "get_trace_executions",
        lambda **kwargs: [sample_execution],
    )

    result = service.get_trace_executions(
        pool=pool,
        user_id=sample_execution["user_id"],
        trace_id="test-trace-123",
    )

    assert len(result) == 1
    assert result[0].trace_id == "test-trace-123"


def test_get_trace_executions_invalid_trace_id(mock_pool):
    pool, connection = mock_pool

    with pytest.raises(ValueError):
        service.get_trace_executions(
            pool=pool,
            user_id=uuid4(),
            trace_id="",
        )


def test_get_trace_executions_trace_id_too_long(mock_pool):
    pool, connection = mock_pool

    with pytest.raises(ValueError):
        service.get_trace_executions(
            pool=pool,
            user_id=uuid4(),
            trace_id="x" * 65,
        )