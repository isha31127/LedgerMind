from collections.abc import Callable
import threading
from typing import Any

DEFAULT_LATENCY_BUCKETS: tuple[float, ...] = (
    0.005,
    0.01,
    0.025,
    0.05,
    0.1,
    0.25,
    0.5,
    1.0,
    2.5,
    5.0,
    10.0,
)

PROMETHEUS_CONTENT_TYPE = "text/plain; version=0.0.4; charset=utf-8"


def _escape_label_value(value: str) -> str:
    return (
        str(value)
        .replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace('"', '\\"')
    )


def _format_labels(
    label_names: tuple[str, ...],
    label_values: tuple[str, ...],
    extra: tuple[str, str] | None = None,
) -> str:
    pairs = [
        f'{name}="{_escape_label_value(val)}"'
        for name, val in zip(label_names, label_values, strict=True)
    ]
    if extra is not None:
        pairs.append(f'{extra[0]}="{_escape_label_value(extra[1])}"')
    if not pairs:
        return ""
    return "{" + ",".join(pairs) + "}"


class _LabeledMetricBase:
    """Shared label validation and thread-safe storage for in-process metrics."""

    metric_type: str = "untyped"

    def __init__(
        self,
        name: str,
        documentation: str,
        labelnames: tuple[str, ...] = (),
    ) -> None:
        self.name = name
        self.documentation = documentation
        self.labelnames = tuple(labelnames)
        self._lock = threading.Lock()

    def _normalize_labels(self, labels: dict[str, Any]) -> tuple[str, ...]:
        if set(labels.keys()) != set(self.labelnames):
            raise ValueError(
                f"Metric {self.name!r} expects labels {self.labelnames}, got {tuple(labels.keys())}."
            )
        return tuple(str(labels[name]) for name in self.labelnames)


class Counter(_LabeledMetricBase):
    """Cumulative Prometheus-compatible counter metric."""

    metric_type = "counter"

    def __init__(
        self,
        name: str,
        documentation: str,
        labelnames: tuple[str, ...] = (),
    ) -> None:
        super().__init__(name, documentation, labelnames)
        self._values: dict[tuple[str, ...], float] = {}

    def inc(self, amount: float = 1.0, **labels: Any) -> None:
        if amount < 0:
            raise ValueError("Counter increment amount must be non-negative.")
        key = self._normalize_labels(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + amount

    def get(self, **labels: Any) -> float:
        key = self._normalize_labels(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def total(self, **filter_labels: Any) -> float:
        with self._lock:
            items = list(self._values.items())
        if not filter_labels:
            return sum(val for _, val in items)
        indices = {
            self.labelnames.index(k): str(v) for k, v in filter_labels.items()
        }
        return sum(
            val
            for key, val in items
            if all(key[idx] == expected for idx, expected in indices.items())
        )

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            items = sorted(self._values.items())
        return [
            {
                "labels": dict(zip(self.labelnames, key, strict=True)),
                "value": val,
            }
            for key, val in items
        ]

    def reset(self) -> None:
        with self._lock:
            self._values.clear()

    def render_prometheus(self) -> list[str]:
        lines = [
            f"# HELP {self.name} {self.documentation}",
            f"# TYPE {self.name} {self.metric_type}",
        ]
        with self._lock:
            items = sorted(self._values.items())
        for key, val in items:
            suffix = _format_labels(self.labelnames, key)
            lines.append(f"{self.name}{suffix} {val:g}")
        return lines


class Gauge(_LabeledMetricBase):
    """Point-in-time Prometheus-compatible gauge metric."""

    metric_type = "gauge"

    def __init__(
        self,
        name: str,
        documentation: str,
        labelnames: tuple[str, ...] = (),
    ) -> None:
        super().__init__(name, documentation, labelnames)
        self._values: dict[tuple[str, ...], float] = {}

    def set(self, value: float, **labels: Any) -> None:
        key = self._normalize_labels(labels)
        with self._lock:
            self._values[key] = float(value)

    def inc(self, amount: float = 1.0, **labels: Any) -> None:
        key = self._normalize_labels(labels)
        with self._lock:
            self._values[key] = self._values.get(key, 0.0) + amount

    def dec(self, amount: float = 1.0, **labels: Any) -> None:
        key = self._normalize_labels(labels)
        with self._lock:
            self._values[key] = max(0.0, self._values.get(key, 0.0) - amount)

    def get(self, **labels: Any) -> float:
        key = self._normalize_labels(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            items = sorted(self._values.items())
        return [
            {
                "labels": dict(zip(self.labelnames, key, strict=True)),
                "value": val,
            }
            for key, val in items
        ]

    def reset(self) -> None:
        with self._lock:
            self._values.clear()

    def render_prometheus(self) -> list[str]:
        lines = [
            f"# HELP {self.name} {self.documentation}",
            f"# TYPE {self.name} {self.metric_type}",
        ]
        with self._lock:
            items = sorted(self._values.items())
        for key, val in items:
            suffix = _format_labels(self.labelnames, key)
            lines.append(f"{self.name}{suffix} {val:g}")
        return lines


class Histogram(_LabeledMetricBase):
    """Latency distribution metric emitting Prometheus cumulative buckets."""

    metric_type = "histogram"

    def __init__(
        self,
        name: str,
        documentation: str,
        labelnames: tuple[str, ...] = (),
        buckets: tuple[float, ...] = DEFAULT_LATENCY_BUCKETS,
    ) -> None:
        super().__init__(name, documentation, labelnames)
        self.buckets = tuple(sorted(buckets))
        self._series: dict[tuple[str, ...], dict[str, Any]] = {}

    def observe(self, value: float, **labels: Any) -> None:
        sample = max(0.0, float(value))
        key = self._normalize_labels(labels)
        with self._lock:
            bucket_data = self._series.get(key)
            if bucket_data is None:
                bucket_data = {
                    "buckets": [0 for _ in self.buckets],
                    "count": 0,
                    "sum": 0.0,
                }
                self._series[key] = bucket_data
            for idx, bound in enumerate(self.buckets):
                if sample <= bound:
                    bucket_data["buckets"][idx] += 1
            bucket_data["count"] += 1
            bucket_data["sum"] += sample

    def snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            items = [
                (key, dict(data), list(data["buckets"]))
                for key, data in sorted(self._series.items())
            ]
        result = []
        for key, data, _counts in items:
            count = data["count"]
            total_sum = data["sum"]
            result.append(
                {
                    "labels": dict(zip(self.labelnames, key, strict=True)),
                    "count": count,
                    "sum_seconds": round(total_sum, 6),
                    "avg_seconds": round(total_sum / count, 6) if count else 0.0,
                }
            )
        return result

    def reset(self) -> None:
        with self._lock:
            self._series.clear()

    def render_prometheus(self) -> list[str]:
        lines = [
            f"# HELP {self.name} {self.documentation}",
            f"# TYPE {self.name} {self.metric_type}",
        ]
        with self._lock:
            items = [
                (key, list(data["buckets"]), data["count"], data["sum"])
                for key, data in sorted(self._series.items())
            ]
        for key, counts, total_count, total_sum in items:
            for bound, bucket_count in zip(self.buckets, counts, strict=True):
                label_str = _format_labels(
                    self.labelnames,
                    key,
                    extra=("le", f"{bound:g}"),
                )
                lines.append(f"{self.name}_bucket{label_str} {bucket_count}")
            inf_labels = _format_labels(self.labelnames, key, extra=("le", "+Inf"))
            lines.append(f"{self.name}_bucket{inf_labels} {total_count}")
            plain_labels = _format_labels(self.labelnames, key)
            lines.append(f"{self.name}_sum{plain_labels} {total_sum:g}")
            lines.append(f"{self.name}_count{plain_labels} {total_count}")
        return lines


class MetricsRegistry:
    """Central registry holding all application, database, and AI agent metrics."""

    def __init__(self) -> None:
        self._metrics: list[_LabeledMetricBase] = []
        self._pool_stats_provider: Callable[[], dict[str, int]] | None = None

    def register(self, metric: Any) -> Any:
        self._metrics.append(metric)
        return metric

    def set_pool_stats_provider(
        self,
        provider: Callable[[], dict[str, int]],
    ) -> None:
        self._pool_stats_provider = provider

    def get_pool_stats(self) -> dict[str, int] | None:
        if self._pool_stats_provider is None:
            return None
        try:
            return self._pool_stats_provider()
        except Exception:
            return None

    def reset(self) -> None:
        for metric in self._metrics:
            metric.reset()


registry = MetricsRegistry()

# ---------------------------------------------------------------------------
# API Request & Error Metrics (LM-12 Section 8.1 & 8.2)
# ---------------------------------------------------------------------------
http_requests_total = registry.register(
    Counter(
        "http_requests_total",
        "Total number of HTTP requests.",
        ("method", "path", "status_code"),
    )
)
http_request_duration_seconds = registry.register(
    Histogram(
        "http_request_duration_seconds",
        "API request processing duration in seconds.",
        ("method", "path"),
    )
)
http_requests_in_progress = registry.register(
    Gauge(
        "http_requests_in_progress",
        "Number of currently active HTTP requests.",
    )
)
http_responses_total = registry.register(
    Counter(
        "http_responses_total",
        "HTTP responses grouped by status class.",
        ("status_class",),
    )
)
http_errors_total = registry.register(
    Counter(
        "http_errors_total",
        "Total number of failed HTTP requests (4xx and 5xx).",
        ("method", "path", "status_code"),
    )
)
http_error_rate = registry.register(
    Gauge(
        "http_error_rate",
        "Ratio of failed HTTP requests to total HTTP requests.",
        ("category",),
    )
)
application_exceptions_total = registry.register(
    Counter(
        "application_exceptions_total",
        "Number of application exceptions.",
        ("exception_type",),
    )
)
database_errors_total = registry.register(
    Counter(
        "database_errors_total",
        "Number of database-related failures.",
        ("operation",),
    )
)

# ---------------------------------------------------------------------------
# Database Pool & Query Metrics (LM-12 Section 8.3)
# ---------------------------------------------------------------------------
db_connections_active = registry.register(
    Gauge(
        "db_connections_active",
        "Active PostgreSQL pool connections.",
    )
)
db_connections_idle = registry.register(
    Gauge(
        "db_connections_idle",
        "Idle PostgreSQL pool connections.",
    )
)
db_connections_max = registry.register(
    Gauge(
        "db_connections_max",
        "Maximum configured PostgreSQL pool connections.",
    )
)
db_query_duration_seconds = registry.register(
    Histogram(
        "db_query_duration_seconds",
        "Database query execution duration in seconds.",
        ("operation",),
    )
)

# ---------------------------------------------------------------------------
# AI Agent & Tool Metrics (LM-12 Section 8.4)
# ---------------------------------------------------------------------------
agent_executions_total = registry.register(
    Counter(
        "agent_executions_total",
        "Total AI agent executions.",
        ("agent_name", "execution_type", "status"),
    )
)
agent_execution_duration_seconds = registry.register(
    Histogram(
        "agent_execution_duration_seconds",
        "Duration of AI agent and tool executions in seconds.",
        ("agent_name", "execution_type"),
    )
)
agent_execution_errors_total = registry.register(
    Counter(
        "agent_execution_errors_total",
        "Number of failed AI agent or tool executions.",
        ("agent_name", "execution_type", "error_code"),
    )
)
agent_tool_executions_total = registry.register(
    Counter(
        "agent_tool_executions_total",
        "Total AI agent tool executions.",
        ("tool_name", "status"),
    )
)
agent_execution_in_progress = registry.register(
    Gauge(
        "agent_execution_in_progress",
        "Number of currently running AI agent executions.",
        ("agent_name",),
    )
)


def register_db_pool_stats_provider(provider: Callable[[], dict[str, int]]) -> None:
    """Register a callback returning live PostgreSQL connection pool metrics."""
    registry.set_pool_stats_provider(provider)


def record_http_request(
    *,
    method: str,
    path: str,
    status_code: int,
    duration_seconds: float,
) -> None:
    """Record API count, duration, status class, and error metrics."""
    norm_method = method.upper()
    status_str = str(status_code)
    status_class = f"{status_code // 100}xx"
    http_requests_total.inc(method=norm_method, path=path, status_code=status_str)
    http_request_duration_seconds.observe(duration_seconds, method=norm_method, path=path)
    http_responses_total.inc(status_class=status_class)
    if status_code >= 400:
        http_errors_total.inc(method=norm_method, path=path, status_code=status_str)


def record_application_exception(exception_type: str) -> None:
    """Increment the application exception counter by exception class name."""
    application_exceptions_total.inc(exception_type=exception_type)


def record_database_error(operation: str) -> None:
    """Increment the database failure counter by operation name."""
    database_errors_total.inc(operation=operation)


def record_db_query(operation: str, duration_seconds: float) -> None:
    """Observe database query duration in seconds."""
    db_query_duration_seconds.observe(duration_seconds, operation=operation)


def record_agent_execution(
    *,
    agent_name: str,
    execution_type: str,
    status: str,
    duration_seconds: float,
    error_code: str | None = None,
) -> None:
    """Record completion counts, latency, and failures for an agent execution."""
    norm_status = status.upper()
    norm_type = execution_type.upper()
    agent_executions_total.inc(
        agent_name=agent_name,
        execution_type=norm_type,
        status=norm_status,
    )
    agent_execution_duration_seconds.observe(
        duration_seconds,
        agent_name=agent_name,
        execution_type=norm_type,
    )
    if norm_status in {"FAILED", "ERROR"}:
        agent_execution_errors_total.inc(
            agent_name=agent_name,
            execution_type=norm_type,
            error_code=error_code or "EXECUTION_FAILED",
        )


def record_tool_execution(
    *,
    tool_name: str,
    status: str,
    duration_seconds: float,
    error_code: str | None = None,
) -> None:
    """Record completion counts, latency, and failures for an agent tool execution."""
    norm_status = status.upper()
    agent_tool_executions_total.inc(tool_name=tool_name, status=norm_status)
    agent_execution_duration_seconds.observe(
        duration_seconds,
        agent_name=tool_name,
        execution_type="TOOL",
    )
    if norm_status in {"FAILED", "ERROR"}:
        agent_execution_errors_total.inc(
            agent_name=tool_name,
            execution_type="TOOL",
            error_code=error_code or "TOOL_EXECUTION_FAILED",
        )


def refresh_runtime_metrics() -> None:
    """Update derived error-rate gauges and live PostgreSQL pool gauges."""
    total_requests = http_requests_total.total()
    total_errors = http_errors_total.total()
    server_errors = http_responses_total.total(status_class="5xx")

    if total_requests > 0:
        http_error_rate.set(round(total_errors / total_requests, 6), category="all_4xx_5xx")
        http_error_rate.set(round(server_errors / total_requests, 6), category="server_5xx")
    else:
        http_error_rate.set(0.0, category="all_4xx_5xx")
        http_error_rate.set(0.0, category="server_5xx")

    pool_stats = registry.get_pool_stats()
    if pool_stats is not None:
        db_connections_active.set(pool_stats.get("active", 0))
        db_connections_idle.set(pool_stats.get("idle", 0))
        db_connections_max.set(pool_stats.get("max", 0))


def render_prometheus_metrics() -> str:
    """Render all registered metrics in Prometheus text exposition format (0.0.4)."""
    refresh_runtime_metrics()
    chunks: list[str] = []
    for metric in registry._metrics:
        chunks.extend(metric.render_prometheus())
    return "\n".join(chunks) + "\n"


def get_metrics_summary() -> dict[str, Any]:
    """Return a structured JSON summary of API, DB, and AI agent metrics."""
    refresh_runtime_metrics()
    total_requests = int(http_requests_total.total())
    total_errors = int(http_errors_total.total())
    server_errors = int(http_responses_total.total(status_class="5xx"))
    total_agent_runs = int(agent_executions_total.total())
    total_agent_errors = int(agent_execution_errors_total.total())

    return {
        "api": {
            "requests_total": total_requests,
            "requests_in_progress": int(http_requests_in_progress.get()),
            "errors_total": total_errors,
            "server_errors_5xx": server_errors,
            "error_rate_all": http_error_rate.get(category="all_4xx_5xx"),
            "error_rate_5xx": http_error_rate.get(category="server_5xx"),
            "by_endpoint": http_requests_total.snapshot(),
            "latency_seconds": http_request_duration_seconds.snapshot(),
            "exceptions_total": application_exceptions_total.snapshot(),
        },
        "database": {
            "connections_active": int(db_connections_active.get()),
            "connections_idle": int(db_connections_idle.get()),
            "connections_max": int(db_connections_max.get()),
            "errors_total": database_errors_total.snapshot(),
            "query_latency_seconds": db_query_duration_seconds.snapshot(),
        },
        "agents": {
            "executions_total": total_agent_runs,
            "errors_total": total_agent_errors,
            "failure_rate": (
                round(total_agent_errors / total_agent_runs, 6)
                if total_agent_runs > 0
                else 0.0
            ),
            "executions": agent_executions_total.snapshot(),
            "duration_seconds": agent_execution_duration_seconds.snapshot(),
            "errors": agent_execution_errors_total.snapshot(),
            "tool_executions": agent_tool_executions_total.snapshot(),
            "in_progress": agent_execution_in_progress.snapshot(),
        },
    }


def reset_metrics() -> None:
    """Clear all metric counters, gauges, and histograms (intended for tests)."""
    registry.reset()


__all__ = [
    "PROMETHEUS_CONTENT_TYPE",
    "Counter",
    "Gauge",
    "Histogram",
    "MetricsRegistry",
    "agent_execution_duration_seconds",
    "agent_execution_errors_total",
    "agent_execution_in_progress",
    "agent_executions_total",
    "agent_tool_executions_total",
    "application_exceptions_total",
    "database_errors_total",
    "db_connections_active",
    "db_connections_idle",
    "db_connections_max",
    "db_query_duration_seconds",
    "get_metrics_summary",
    "http_error_rate",
    "http_errors_total",
    "http_request_duration_seconds",
    "http_requests_in_progress",
    "http_requests_total",
    "http_responses_total",
    "record_agent_execution",
    "record_application_exception",
    "record_database_error",
    "record_db_query",
    "record_http_request",
    "record_tool_execution",
    "refresh_runtime_metrics",
    "register_db_pool_stats_provider",
    "registry",
    "render_prometheus_metrics",
    "reset_metrics",
]
