# LedgerMind – Observability Design

## 1. Introduction

This document defines the observability standards for the LedgerMind backend. It establishes how application logs, API metrics, database performance, authentication events, and AI agent executions will be monitored.

The observability architecture will use Prometheus, Grafana, Loki, Tempo, and OpenTelemetry to support monitoring, troubleshooting, performance analysis, and system reliability.

The backend is developed using FastAPI and PostgreSQL, with Psycopg and raw SQL for database operations.

## 2. Observability Objectives

The primary objectives of observability are:

- Monitor API requests, response times, and error rates.
- Maintain structured application logs for debugging and troubleshooting.
- Track authentication activities and important user actions.
- Monitor AI agent and tool executions.
- Measure database connection health and query performance.
- Trace requests across API endpoints, database operations, and AI agents.
- Detect application failures and performance bottlenecks.
- Protect sensitive user and financial information in logs.

## 3. Observability Architecture

The observability architecture consists of the following components:

| Component | Responsibility |
|---|---|
| FastAPI | Generates application events and exposes backend metrics. |
| OpenTelemetry | Collects distributed traces and application instrumentation data. |
| Prometheus | Collects and stores application and infrastructure metrics. |
| Grafana | Provides dashboards for monitoring metrics, logs, and traces. |
| Loki | Centralized storage and querying of application logs. |
| Tempo | Stores and retrieves distributed traces. |
| PostgreSQL | Stores structured business audit records, authentication events, and AI agent execution records. |

### 3.1 Data Flow

1. FastAPI generates structured application logs and API metrics.
2. OpenTelemetry instruments API requests, database operations, and AI agent executions.
3. Metrics are collected by Prometheus.
4. Application logs are forwarded to Loki.
5. Distributed traces are collected and stored in Tempo.
6. Grafana provides a unified interface for visualizing metrics, logs, and traces.
7. Important business and security events are stored in PostgreSQL using dedicated tables.

## 4. Logging Standards

### 4.1 Log Format

The backend shall use structured JSON logging to maintain consistent and machine-readable log records.

Each log entry should contain the following fields whenever applicable:

| Field | Description |
|---|---|
| timestamp | Date and time when the event occurred. |
| level | Severity level of the log. |
| service_name | Name of the application or service. |
| logger_name | Component generating the log. |
| event | Name of the event being recorded. |
| message | Short description of the event. |
| request_id | Unique identifier for the API request. |
| trace_id | Identifier connecting related distributed operations. |
| span_id | Identifier of an individual operation within a trace. |
| user_id | User identifier, when appropriate and safe to include. |
| endpoint | API endpoint associated with the event. |
| http_method | HTTP method used by the request. |
| status_code | HTTP response status code. |
| exception_type | Type of exception, if applicable. |
| metadata | Additional non-sensitive contextual information. |

### 4.2 Example JSON Log

```json
{
  "timestamp": "2026-12-12T10:30:00Z",
  "level": "INFO",
  "service_name": "ledgermind-api",
  "logger_name": "transaction",
  "event": "TRANSACTION_CREATED",
  "message": "Transaction created successfully",
  "request_id": "550e8400-e29b-41d4-a716-446655440000",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "http_method": "POST",
  "endpoint": "/api/v1/transactions",
  "status_code": 201
}
```

### 4.3 Log Severity Levels

The application shall use the following severity levels:

| Level | Purpose |
|---|---|
| DEBUG | Detailed information useful during development and debugging. |
| INFO | Normal application activities and successful operations. |
| WARNING | Unexpected situations that do not stop application execution. |
| ERROR | Errors that prevent an operation from completing successfully. |
| CRITICAL | Severe failures that may affect overall application availability. |

### 4.4 Application Events

The application should generate logs for important activities, including:

- Application startup and shutdown.
- API request processing.
- Database connection establishment and failures.
- User registration and authentication activities.
- Financial transaction operations.
- Budget and financial goal operations.
- Statement upload and processing.
- AI agent and tool execution.
- External AI provider failures.
- Unexpected application exceptions.

### 4.5 Exception Logging

Exceptions shall be logged with relevant diagnostic information, including:

- Exception type.
- Error message after sanitization.
- Request ID and trace ID, when available.
- Affected application component.
- Timestamp.
- Relevant non-sensitive metadata.

Sensitive information, credentials, and private financial data must not be included in exception messages or stack traces.

## 5. Request ID and Trace Correlation

### 5.1 Request ID

Every incoming API request should have a unique request identifier.

- Generate a UUID request ID when one is not supplied.
- Propagate the request ID through relevant application components.
- Include the request ID in application logs.
- Return the request ID in the API response header where appropriate.
- Use the request ID to correlate logs associated with the same request.

### 5.2 Trace ID and Span ID

OpenTelemetry shall be used to generate and propagate distributed trace information.

- A trace ID identifies the complete execution flow.
- A span ID identifies an individual operation within that flow.
- Related API, database, and agent operations should share the same trace context.
- Use the W3C Trace Context standard through `traceparent` and `tracestate` headers where applicable.

Request IDs and trace IDs serve different purposes. Request IDs correlate application-level logs, while trace IDs connect operations across distributed components.

## 6. Audit and Authentication Event Standards

Business and security-related activities shall be recorded separately from ordinary technical application logs.

### 6.1 Audit Logs

The `audit_logs` table shall maintain records of important user and administrative actions.

Examples of activities that should be audited include:

- User registration.
- Creation, modification, and deletion of financial transactions.
- Budget creation and modification.
- Financial goal creation and modification.
- Statement uploads.
- Role assignment and revocation.
- Permission changes.
- Account deletion.

Audit records should identify the actor, action, affected resource, and event time using the fields defined in the finalized database schema.

Audit records must be protected against unauthorized modification or deletion.

### 6.2 Authentication Events

The `authentication_events` table shall record authentication-related activities.

The supported `event_type` values are:

| Event Type | Description |
|---|---|
| LOGIN | Records successful and failed login attempts. |
| LOGOUT | Records user logout events. |
| TOKEN_REFRESH | Records successful and failed token refresh attempts. |
| PASSWORD_RESET | Records password reset activities and their outcomes. |

The event outcome shall be recorded using the existing outcome field in the database schema.

User registration shall be treated as an audit event rather than introducing an unsupported authentication event type.

Authentication event records must never contain passwords, access tokens, refresh tokens, or other credentials.

## 7. AI Agent Execution Monitoring

LedgerMind contains multiple AI-powered modules, including Expense Analysis, Budget Planning, Investment Research, Financial Goal, and Financial Advisor.

The `agent_execution_logs` table shall track AI agent and tool executions.

### 7.1 Database Fields

| Field | Purpose |
|---|---|
| id | Unique execution log identifier. |
| user_id | User who initiated the execution; nullable. |
| agent_name | Name of the executing agent. |
| execution_type | Identifies whether the execution is an AGENT or TOOL. |
| parent_execution_id | Links a child execution to its parent execution. |
| status | Execution status: RUNNING, SUCCESS, or FAILED. |
| trace_id | Connects the execution to an OpenTelemetry trace. |
| started_at | Execution start timestamp. |
| completed_at | Execution completion timestamp. |
| duration_ms | Execution duration in milliseconds. |
| error_code | Error identifier, when applicable. |
| error_message | Sanitized error description. |
| metadata | Additional non-sensitive execution information. |

### 7.2 Monitoring Requirements

The system shall:

- Record the start of each agent and tool execution.
- Update the execution status when an operation completes or fails.
- Record execution duration using `duration_ms`.
- Maintain parent-child relationships using `parent_execution_id`.
- Associate executions with their corresponding trace using `trace_id`.
- Record sanitized error information for failed executions.
- Monitor agent execution counts, failures, and response durations.

The status shall be updated from RUNNING to SUCCESS or FAILED when the execution finishes.

## 8. Metrics Collection Standards

Prometheus shall collect metrics to monitor API performance, database health, and AI agent execution.

### 8.1 API Metrics

| Metric Name | Type | Description |
|---|---|---|
| http_requests_total | Counter | Total number of incoming HTTP requests. |
| http_request_duration_seconds | Histogram | Time taken to process HTTP requests. |
| http_requests_in_progress | Gauge | Number of requests currently being processed. |
| http_errors_total | Counter | Total number of failed HTTP requests. |
| application_exceptions_total | Counter | Total number of application exceptions. |

### 8.2 Database Metrics

| Metric Name | Type | Description |
|---|---|---|
| db_connections_active | Gauge | Number of active database connections. |
| db_connections_idle | Gauge | Number of idle database connections. |
| db_connections_max | Gauge | Maximum configured database connections. |
| db_connection_errors_total | Counter | Total number of database connection errors. |
| db_query_duration_seconds | Histogram | Time taken to execute database queries. |
| database_errors_total | Counter | Total number of database operation errors. |

### 8.3 AI Agent Metrics

| Metric Name | Type | Description |
|---|---|---|
| agent_executions_total | Counter | Total number of agent executions. |
| agent_execution_duration_seconds | Histogram | Time taken to complete agent executions. |
| agent_execution_errors_total | Counter | Total number of failed agent executions. |
| agent_tool_executions_total | Counter | Total number of tool executions. |
| agent_execution_in_progress | Gauge | Number of currently running agent executions. |
| agent_timeouts_total | Counter | Total number of agent execution timeouts. |

### 8.4 Metric Label Standards

Metrics may use labels such as:

- HTTP method.
- API endpoint template.
- HTTP status code.
- Agent name.
- Execution type.
- Execution status.

High-cardinality and sensitive values must not be used as metric labels. Examples include user IDs, request IDs, trace IDs, email addresses, and account identifiers.

## 9. Distributed Tracing Standards

OpenTelemetry shall provide distributed tracing across the LedgerMind backend.

The tracing implementation should cover:

- Incoming FastAPI requests.
- Outgoing HTTP requests to external services.
- PostgreSQL operations performed through Psycopg.
- AI agent execution workflows.
- Tool execution within agents.
- External AI provider interactions.

Each trace should contain spans representing individual operations.

Spans should capture relevant information such as:

- Operation name.
- Start and end timestamps.
- Execution duration.
- Operation status.
- Parent-child relationships.
- Trace and span identifiers.
- Relevant non-sensitive attributes.

Sensitive financial information, authentication credentials, and private user data must not be included in span attributes.

## 10. Monitoring Architecture

### 10.1 Prometheus

Prometheus shall collect and store application metrics, including API performance, database health, and AI agent execution metrics.

### 10.2 Grafana

Grafana shall provide dashboards for visualizing monitoring information.

The planned dashboards include:

- API performance dashboard.
- Database health dashboard.
- AI agent execution dashboard.
- Application health dashboard.
- Error and exception monitoring dashboard.

### 10.3 Loki

Loki shall act as the centralized log aggregation system.

It shall collect structured JSON application logs and support log searching and troubleshooting.

Request IDs and trace IDs should remain available as structured log fields. They should not be used as high-cardinality index labels.

### 10.4 Tempo

Tempo shall store and retrieve distributed traces collected through OpenTelemetry.

It shall help identify slow operations, failed requests, and performance bottlenecks across API, database, and agent workflows.

### 10.5 Integration Overview

| Tool | Primary Responsibility |
|---|---|
| Prometheus | Metrics collection and storage. |
| Grafana | Monitoring dashboards and visualization. |
| Loki | Centralized application log storage. |
| Tempo | Distributed trace storage. |
| OpenTelemetry | Instrumentation and trace context propagation. |

## 11. Optional Application Logs Table

The `application_logs` table is an optional component of the LedgerMind database design.

Its purpose is to store selected structured application events in PostgreSQL when database-level persistence is required.

The following standards shall apply:

- The table shall remain optional.
- Loki shall be the primary centralized storage for technical application logs.
- The optional table may store selected application-level events.
- All fields and constraints must follow the finalized database design.
- The table should not duplicate every technical log already stored in Loki.

## 12. Security and Sensitive Data Protection

Logging and monitoring must follow strict security standards.

The system shall never log:

- User passwords or password hashes.
- JWT access tokens or refresh tokens.
- API keys and secret keys.
- Database credentials.
- Authorization headers.
- Bank account credentials or payment credentials.
- Private financial statement contents.
- Unnecessary personally identifiable information.
- Raw AI prompts or responses containing private financial information.

Additional security requirements:

- Sanitize exception messages before logging.
- Avoid exposing internal stack traces through API responses.
- Return safe and meaningful error messages to clients.
- Restrict access to logs, metrics, and traces.
- Avoid storing sensitive information in trace attributes or metric labels.
- Protect audit records against unauthorized access and modification.

## 13. Implementation Scope

This document defines the observability design and integration standards for LedgerMind.

The following activities are included in this design:

- Structured JSON logging standards.
- Request ID and trace correlation.
- Audit and authentication event standards.
- API, database, and AI agent metrics.
- Distributed tracing requirements.
- Monitoring architecture and tool responsibilities.
- Security and sensitive data protection.

Actual installation, configuration, instrumentation, exporter setup, dashboard creation, retention policies, and alert configuration shall be handled through subsequent implementation tasks.

The observability stack shall be implemented without Docker.

## 14. Conclusion

The observability architecture will provide LedgerMind with a consistent approach to monitoring application behavior, API performance, database operations, and AI agent executions.

By combining structured logging, metrics collection, distributed tracing, and PostgreSQL-based audit records, the system will support effective troubleshooting, performance analysis, and security monitoring.

Prometheus, Grafana, Loki, Tempo, and OpenTelemetry will provide the foundation for the planned observability implementation.
