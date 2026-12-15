import asyncio
from datetime import UTC, datetime
import json
import logging
from unittest.mock import MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from app.core.authorization import ROLE_PERMISSIONS, RoleName
from app.core.config import settings
from app.core.logging_config import JSONFormatter, RequestContextFilter, request_id_var, span_id_var, trace_id_var
from app.core.observability import get_trace_id
from app.core.security import create_access_token
from app.db.connection import get_db_connection
from app.main import app
from app.modules.orchestration.context import ExecutionContext
from app.modules.orchestration.executor import AgentExecutor
from app.modules.orchestration.registry import AgentRegistry
from app.modules.orchestration.schema import AgentName, ExecutionStatus
from app.modules.orchestration.service import AgentOrchestrator
from app.observability.execution_tracker import ExecutionTrackingCallbackHandler
from app.observability.metrics import (
    PROMETHEUS_CONTENT_TYPE,
    get_metrics_summary,
    render_prometheus_metrics,
    reset_metrics,
)
from app.observability.tracing import (
    clear_recorded_spans,
    get_recent_spans,
    is_valid_span_id,
    is_valid_trace_id,
    parse_traceparent,
    start_span,
)
from tests.modules.conftest import FakeConnection


@pytest.fixture(autouse=True)
def _clean_observability_state():
    reset_metrics()
    clear_recorded_spans()
    yield
    reset_metrics()
    clear_recorded_spans()


class _SuccessAgent:
    async def execute(self, message, input_data, context):
        with start_span(
            "tool.compute_expense_summary",
            component="agent",
            attributes={"amount": "1000.00", "category_count": 3},
        ):
            return {"ok": True, "trace_id": context.get("metadata", {}).get("trace_id")}


class _FailingAgent:
    async def execute(self, message, input_data, context):
        raise RuntimeError("agent downstream timeout")


class _InMemoryOrchestrationRepo:
    def __init__(self) -> None:
        self.created: list[dict] = []
        self.completed: list[dict] = []

    def create_execution(
        self,
        *,
        user_id,
        agent_name,
        execution_type,
        parent_execution_id=None,
        trace_id=None,
        metadata=None,
    ):
        exec_id = uuid4()
        self.created.append(
            {
                "id": exec_id,
                "user_id": user_id,
                "agent_name": agent_name,
                "execution_type": execution_type,
                "parent_execution_id": parent_execution_id,
                "trace_id": trace_id,
                "metadata": metadata,
            }
        )
        return exec_id

    def complete_execution(
        self,
        *,
        execution_id,
        status,
        metadata=None,
        error_code=None,
        error_message=None,
    ):
        self.completed.append(
            {
                "execution_id": execution_id,
                "status": status,
                "metadata": metadata,
                "error_code": error_code,
                "error_message": error_message,
            }
        )


def _rbac_rows(role: RoleName) -> list[dict[str, str]]:
    return [
        {"role_name": role.value, "permission_name": perm.value}
        for perm in sorted(ROLE_PERMISSIONS[role], key=lambda item: item.value)
    ]


def test_api_request_counts_latency_and_error_rates_exposed_on_prometheus_endpoint() -> None:
    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        TestClient(app) as client,
    ):
        r1 = client.get("/health")
        r2 = client.get("/health")
        r_missing = client.get("/does-not-exist-probe")
        r_metrics = client.get("/metrics")

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r_missing.status_code == 404
    assert r_metrics.status_code == 200
    assert r_metrics.headers["content-type"].startswith(PROMETHEUS_CONTENT_TYPE.split(";")[0])

    body = r_metrics.text
    assert 'http_requests_total{method="GET",path="/health",status_code="200"} 2' in body
    assert 'http_requests_total{method="GET",path="<unmatched>",status_code="404"} 1' in body
    assert 'http_errors_total{method="GET",path="<unmatched>",status_code="404"} 1' in body
    assert 'http_request_duration_seconds_count{method="GET",path="/health"} 2' in body
    assert 'http_error_rate{category="all_4xx_5xx"}' in body
    assert 'http_requests_in_progress 1' in body
    assert 'db_connections_active' in body

    summary = get_metrics_summary()
    assert summary["api"]["requests_total"] == 4
    assert summary["api"]["requests_in_progress"] == 0
    assert summary["api"]["errors_total"] == 1
    assert summary["api"]["error_rate_all"] == pytest.approx(0.25)
    assert summary["api"]["error_rate_5xx"] == 0.0


def test_w3c_trace_context_correlation_and_validation() -> None:
    incoming_trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
    incoming_parent_span = "00f067aa0ba902b7"
    incoming_traceparent = f"00-{incoming_trace_id}-{incoming_parent_span}-01"
    custom_req_id = "12345678-abcd-1234"

    with (
        patch("app.main.open_pool"),
        patch("app.main.close_pool"),
        TestClient(app) as client,
    ):
        valid_resp = client.get(
            "/health",
            headers={
                "X-Request-ID": custom_req_id,
                "traceparent": incoming_traceparent,
            },
        )
        invalid_resp = client.get(
            "/health",
            headers={
                "X-Request-ID": "bad/req/id",
                "traceparent": "00-00000000000000000000000000000000-00f067aa0ba902b7-01",
            },
        )

    assert valid_resp.headers["X-Request-ID"] == custom_req_id
    parsed_valid = parse_traceparent(valid_resp.headers.get("traceparent"))
    assert parsed_valid is not None
    assert parsed_valid[0] == incoming_trace_id
    assert parsed_valid[1] != incoming_parent_span

    assert invalid_resp.headers["X-Request-ID"] != "bad/req/id"
    parsed_invalid = parse_traceparent(invalid_resp.headers.get("traceparent"))
    assert parsed_invalid is not None
    assert parsed_invalid[0] != "0" * 32

    spans = get_recent_spans(trace_id=incoming_trace_id)
    assert len(spans) == 1
    assert spans[0]["parent_span_id"] == incoming_parent_span
    assert spans[0]["request_id"] == custom_req_id
    assert request_id_var.get() == "-"
    assert trace_id_var.get() == "-"
    assert span_id_var.get() == "-"


def test_json_logs_include_active_trace_and_span_and_redact_sensitive_attrs() -> None:
    with start_span(
        "service.process",
        component="service",
        attributes={"password": "raw-password", "safe_flag": True},
    ) as ctx:
        assert ctx is not None
        assert is_valid_trace_id(ctx["trace_id"])
        assert is_valid_span_id(ctx["span_id"])
        assert get_trace_id() == ctx["trace_id"]

        record = logging.LogRecord(
            name="app.service",
            level=logging.INFO,
            pathname="service.py",
            lineno=42,
            msg="Processing workflow",
            args=(),
            exc_info=None,
        )
        RequestContextFilter().filter(record)
        payload = json.loads(JSONFormatter().format(record))

        assert payload["trace_id"] == ctx["trace_id"]
        assert payload["span_id"] == ctx["span_id"]

    recorded = get_recent_spans(trace_id=ctx["trace_id"])[0]
    assert recorded["attributes"]["password"] == "[REDACTED]"
    assert recorded["attributes"]["safe_flag"] is True


def test_agent_orchestration_metrics_and_distributed_trace_propagation() -> None:
    registry = AgentRegistry()
    registry.register(AgentName.EXPENSE_ANALYSIS, _SuccessAgent())
    registry.register(AgentName.BUDGET_PLANNING, _FailingAgent())

    repo = _InMemoryOrchestrationRepo()
    executor = AgentExecutor(registry)
    orchestrator = AgentOrchestrator(registry, executor, repo)

    async def _run():
        with start_span("api.orchestrate", kind="SERVER", component="http") as http_span:
            assert http_span is not None
            response = await orchestrator.execute_workflow(
                user_id=uuid4(),
                message="analyze budget",
                agents=[AgentName.EXPENSE_ANALYSIS, AgentName.BUDGET_PLANNING],
            )
            return http_span["trace_id"], response

    trace_id, response = asyncio.run(_run())

    assert response.status == ExecutionStatus.PARTIALLY_COMPLETED
    assert len(repo.created) == 3
    assert all(entry["trace_id"] == trace_id for entry in repo.created)

    spans = get_recent_spans(trace_id=trace_id)
    span_names = {s["name"] for s in spans}
    assert {
        "api.orchestrate",
        "orchestration.execute_workflow",
        "agent.expense_analysis",
        "tool.compute_expense_summary",
        "agent.budget_planning",
    }.issubset(span_names)

    by_name = {s["name"]: s for s in spans}
    assert by_name["agent.budget_planning"]["status"] == "ERROR"
    assert by_name["agent.budget_planning"]["error_type"] == "RuntimeError"
    assert by_name["tool.compute_expense_summary"]["attributes"]["amount"] == "[REDACTED]"

    summary = get_metrics_summary()
    assert summary["agents"]["executions_total"] == 3
    assert summary["agents"]["errors_total"] == 1
    assert all(item["value"] == 0 for item in summary["agents"]["in_progress"])

    prom_text = render_prometheus_metrics()
    assert (
        'agent_executions_total{agent_name="expense_analysis",execution_type="AGENT",status="COMPLETED"} 1'
        in prom_text
    )
    assert (
        'agent_execution_errors_total{agent_name="budget_planning",execution_type="AGENT",error_code="AGENT_EXECUTION_ERROR"} 1'
        in prom_text
    )


def test_tool_callback_tracks_duration_and_failures() -> None:
    pool = MagicMock()
    conn = MagicMock()
    pool.connection.return_value.__enter__.return_value = conn

    exec_id = uuid4()
    with patch(
        "app.observability.execution_tracker.start_execution",
        return_value={"id": exec_id},
    ), patch("app.observability.execution_tracker.finish_execution"):
        handler = ExecutionTrackingCallbackHandler(
            pool=pool,
            user_id=uuid4(),
            trace_id="4bf92f3577b34da6a3ce929d0e0e4736",
            parent_execution_id=uuid4(),
        )
        run_ok = uuid4()
        run_err = uuid4()
        handler.on_tool_start({"name": "sql_lookup"}, "q", run_id=run_ok)
        handler.on_tool_end("ok", run_id=run_ok)
        handler.on_tool_start({"name": "risk_tool"}, "q", run_id=run_err)
        handler.on_tool_error(RuntimeError("boom"), run_id=run_err)

    prom = render_prometheus_metrics()
    assert 'agent_tool_executions_total{tool_name="sql_lookup",status="SUCCESS"} 1' in prom
    assert 'agent_tool_executions_total{tool_name="risk_tool",status="FAILED"} 1' in prom
    assert (
        'agent_execution_errors_total{agent_name="risk_tool",execution_type="TOOL",error_code="TOOL_EXECUTION_FAILED"} 1'
        in prom
    )


def test_monitoring_endpoints_rbac_and_prometheus_token_protection(monkeypatch) -> None:
    user_id = uuid4()
    user_row = {
        "id": user_id,
        "full_name": "Regular User",
        "email": "user@example.com",
        "created_at": datetime.now(UTC),
    }
    admin_id = uuid4()
    admin_row = {
        "id": admin_id,
        "full_name": "Admin User",
        "email": "admin@example.com",
        "created_at": datetime.now(UTC),
    }

    conn = FakeConnection(
        side_effects=[
            # USER on GET /api/v1/monitoring/metrics -> 403
            user_row,
            _rbac_rows(RoleName.USER),
            # ADMIN on GET /api/v1/monitoring/metrics -> 200
            admin_row,
            _rbac_rows(RoleName.ADMIN),
            # ADMIN on GET /api/v1/monitoring/traces -> 200
            admin_row,
            _rbac_rows(RoleName.ADMIN),
        ]
    )
    app.dependency_overrides[get_db_connection] = lambda: conn

    from pydantic import SecretStr

    monkeypatch.setattr(settings, "metrics_auth_token", SecretStr("scrape-secret-token"))
    try:
        with (
            patch("app.main.open_pool"),
            patch("app.main.close_pool"),
            TestClient(app) as client,
        ):
            assert client.get("/metrics").status_code == 401
            assert (
                client.get(
                    "/metrics",
                    headers={"Authorization": "Bearer wrong-token"},
                ).status_code
                == 403
            )
            r_scrape = client.get(
                "/metrics",
                headers={"Authorization": "Bearer scrape-secret-token"},
            )
            assert r_scrape.status_code == 200

            assert client.get("/api/v1/monitoring/metrics").status_code == 401
            assert (
                client.get(
                    "/api/v1/monitoring/metrics",
                    headers={"Authorization": f"Bearer {create_access_token(user_id)}"},
                ).status_code
                == 403
            )
            r_admin_metrics = client.get(
                "/api/v1/monitoring/metrics",
                headers={"Authorization": f"Bearer {create_access_token(admin_id)}"},
            )
            assert r_admin_metrics.status_code == 200
            assert "api" in r_admin_metrics.json()
            assert "agents" in r_admin_metrics.json()

            r_admin_traces = client.get(
                "/api/v1/monitoring/traces?limit=10",
                headers={"Authorization": f"Bearer {create_access_token(admin_id)}"},
            )
            assert r_admin_traces.status_code == 200
            assert "spans" in r_admin_traces.json()
    finally:
        app.dependency_overrides.clear()
