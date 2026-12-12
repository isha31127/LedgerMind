# LedgerMind – Observability Design

**Project:** LedgerMind – Autonomous Personal Finance Manager  
**Backend:** FastAPI (Python)  
**Database:** PostgreSQL (Neon)  
**Logging Format:** Structured JSON  
**Metrics:** Prometheus  
**Visualization:** Grafana  
**Log Aggregation:** Loki  
**Distributed Tracing:** OpenTelemetry and Tempo  
**Status:** Design Specification  
**Related Issue:** LM-12 – Define Observability Logging and Monitoring Standards

---

## 1. Introduction

This document defines the observability standards for the LedgerMind backend. It establishes how application logs, API requests, errors, database operations, and AI agent executions will be recorded, monitored, and analyzed.

The observability design aims to provide administrators and developers with sufficient information to identify system failures, investigate unexpected behavior, monitor application performance, and track AI agent execution.

The observability architecture integrates the following technologies:

- **Prometheus:** Collects application and infrastructure metrics.
- **Grafana:** Provides dashboards for monitoring system performance.
- **Loki:** Collects and stores structured application logs.
- **Tempo:** Stores and retrieves distributed traces.
- **OpenTelemetry:** Provides instrumentation and trace context propagation across application components.

The project will use these tools without Docker. Deployment, installation, and configuration will be addressed in a subsequent implementation issue.

## 2. Observability Objectives

The observability implementation will follow these objectives:

1. Maintain structured and consistent application logs.
2. Track API requests and correlate related application events.
3. Record important user, administrator, and authentication activities.
4. Monitor API performance, database connectivity, and AI agent execution.
5. Trace requests across routers, services, repositories, and AI agents.
6. Identify application failures and unexpected behavior.
7. Prevent sensitive financial and authentication information from appearing in logs.
8. Provide centralized monitoring through Grafana dashboards.

## 3. Observability Architecture

LedgerMind will use a centralized observability architecture in which the FastAPI backend generates logs, metrics, and traces.

### 3.1 Architecture Components

| Component | Responsibility |
|---|---|
| FastAPI Backend | Generates application events, metrics, and traces. |
| Structured Logging | Produces machine-readable JSON logs. |
| OpenTelemetry | Instruments requests and propagates trace context. |
| Prometheus | Collects application metrics. |
| Loki | Stores and queries application logs. |
| Tempo | Stores distributed traces. |
| Grafana | Visualizes metrics, logs, and traces. |
| PostgreSQL | Stores audit, authentication, and agent execution records. |

### 3.2 Data Flow

1. A client sends an HTTP request to the FastAPI backend.
2. Middleware generates a request ID and extracts or establishes the distributed trace context.
3. The request passes through routers, services, repositories, and AI agents as required.
4. Application components generate structured logs.
5. OpenTelemetry records trace spans for relevant operations.
6. Prometheus collects application performance metrics.
7. Logs are forwarded to Loki and traces are exported to Tempo.
8. Grafana provides dashboards and allows administrators to investigate related metrics, logs, and traces.
9. Important user activities and authentication events are stored in their respective PostgreSQL tables.

## 4. Structured Logging Standards

### 4.1 Logging Format

LedgerMind shall use structured JSON logging.

Each log entry should contain the following fields whenever applicable:

| Field | Description |
|---|---|
| timestamp | UTC timestamp when the event occurred. |
| level | Log severity level. |
| service_name | Name of the application service. |
| logger_name | Python module or logger generating the event. |
| event | Machine-readable event identifier. |
| message | Human-readable event description. |
| request_id | Unique identifier associated with the API request. |
| trace_id | Distributed trace identifier. |
| span_id | Identifier of the current trace span. |
| user_id | User identifier, when applicable and permitted. |
| endpoint | API endpoint associated with the event. |
| http_method | HTTP method used by the request. |
| status_code | HTTP response status code. |
| exception_type | Exception class name, when applicable. |
| metadata | Additional sanitized structured information. |

Fields that are unavailable or irrelevant to an event may be omitted or represented as null according to the logging implementation.

### 4.2 Example JSON Log

```json
{
  "timestamp": "2026-12-12T16:30:00Z",
  "level": "WARNING",
  "service_name": "ledgermind-api",
  "logger_name": "app.modules.auth.service",
  "event": "authentication_failed",
  "message": "Invalid login credentials",
  "request_id": "a1b2c3d4-1111-2222-3333-444455556666",
  "trace_id": "abcdef1234567890abcdef1234567890",
  "span_id": "1234567890abcdef",
  "user_id": null,
  "endpoint": "/api/v1/auth/login",
  "http_method": "POST",
  "status_code": 401,
  "exception_type": null,
  "metadata": {
    "reason": "invalid_credentials"
  }
}
```

The example is illustrative. Production logs must use valid generated identifiers and sanitized metadata.

### 4.3 Log Severity Levels

LedgerMind shall use the following standard logging levels:

| Level | Description | Example |
|---|---|---|
| DEBUG | Detailed diagnostic information used during development and troubleshooting. | Database query execution details without sensitive parameters. |
| INFO | Normal application operations and successful events. | API request completed successfully. |
| WARNING | Unexpected but recoverable situations. | Failed login attempt or external service timeout. |
| ERROR | An operation failed and requires investigation. | Database query failure or agent execution error. |
| CRITICAL | Severe failures that may affect application availability. | Application startup failure or critical service outage. |

### 4.4 Application Events to Be Logged

The following events shall generate structured application logs:

**API Events**
- Incoming API request.
- Request completion.
- HTTP response status and processing duration.
- Invalid request payload.
- Authorization failure.
- Unexpected server errors.

**Database Events**
- Database connection establishment.
- Database connection failure.
- Database connection pool exhaustion.
- Query execution failures.
- Transaction commit or rollback failures.

**AI Agent Events**
- Agent execution started.
- Agent execution completed.
- Agent execution failed.
- Tool execution started and completed.
- External AI service failures.
- Agent execution timeout.

**Application Events**
- Application startup and shutdown.
- Configuration loading failures.
- Background task failures.
- External service connectivity issues.

Successful operations should be logged at INFO level, while unexpected or failed operations should use the appropriate WARNING, ERROR, or CRITICAL level.

### 4.5 Exception Logging

Exception logging shall follow these rules:

1. Record the exception type and a sanitized error message.
2. Include request ID and trace ID whenever available.
3. Capture stack traces for unexpected application errors.
4. Avoid exposing internal stack traces in HTTP responses.
5. Do not log sensitive request payloads or authentication credentials.
6. Avoid logging the same exception repeatedly at multiple application layers.
7. Use a centralized exception handler for consistent error reporting.

## 5. Request ID and Trace Correlation

### 5.1 Request ID

Every incoming API request shall have a unique request ID.

The request ID will be generated using a UUID when the client does not provide a valid correlation ID.

The request ID shall:

- Be generated or validated by FastAPI middleware.
- Be included in the HTTP response headers.
- Be available throughout the request lifecycle.
- Be included in application logs.
- Be associated with relevant audit and authentication records.
- Be propagated to relevant internal operations.

A request ID identifies one HTTP request, whereas a trace ID identifies the distributed operation associated with that request.

### 5.2 Trace ID and Span ID

Distributed tracing shall use the OpenTelemetry trace context standard.

- **Trace ID:** Identifies the complete execution flow.
- **Span ID:** Identifies an individual operation within the trace.
- **Parent Span ID:** Establishes the relationship between related operations.

Trace context should propagate through API middleware, service operations, database calls, and AI agent execution.

W3C Trace Context headers (`traceparent` and `tracestate`) shall be used for distributed propagation where applicable.

Invalid incoming trace context must not be trusted blindly.

## 6. Audit and Authentication Event Standards

LedgerMind shall distinguish technical application logging from security and business activity records.

### 6.1 Audit Logs

The `audit_logs` table shall record important actions performed by users, administrators, and system processes.

The following actions require audit records:

| Action | Resource Type | Description |
|---|---|---|
| USER_REGISTERED | USER | New user registration. |
| TRANSACTION_CREATED | TRANSACTION | Creation of a financial transaction. |
| TRANSACTION_UPDATED | TRANSACTION | Modification of a financial transaction. |
| TRANSACTION_DELETED | TRANSACTION | Deletion of a financial transaction. |
| BUDGET_CREATED | BUDGET | Creation of a budget. |
| BUDGET_UPDATED | BUDGET | Modification of a budget. |
| GOAL_CREATED | FINANCIAL_GOAL | Creation of a financial goal. |
| GOAL_UPDATED | FINANCIAL_GOAL | Modification of a financial goal. |
| STATEMENT_UPLOADED | STATEMENT_UPLOAD | Uploading a financial statement. |
| ROLE_ASSIGNED | USER_ROLE | Assignment of a user role. |
| ROLE_REVOKED | USER_ROLE | Revocation of a user role. |
| PERMISSION_UPDATED | ROLE_PERMISSION | Modification of role permissions. |
| ACCOUNT_DELETED | ACCOUNT | Deletion of a financial account. |

Audit records shall capture:

- Actor user ID, where available.
- Actor type (USER, ADMIN, SYSTEM).
- Action performed.
- Resource type and resource ID.
- Request ID and trace ID.
- Outcome (SUCCESS, FAILURE, DENIED).
- Sanitized metadata.
- Event timestamp.

Audit records must be protected against unauthorized modification or deletion.

### 6.2 Authentication Events

The `authentication_events` table shall record authentication-related activities.

| Event | Status | Description |
|---|---|---|
| LOGIN | SUCCESS | Successful user login. |
| LOGIN | FAILURE | Login attempt with invalid credentials. |
| LOGOUT | SUCCESS | Successful logout. |
| TOKEN_REFRESH | SUCCESS | Successful access-token refresh. |
| TOKEN_REFRESH | FAILURE | Failed token refresh. |
| PASSWORD_RESET | SUCCESS | Successful password reset. |
| PASSWORD_RESET | FAILURE | Failed password reset. |
| REGISTRATION | SUCCESS | Successful user registration. |

Authentication records shall capture:

- User ID, if identifiable.
- Event type.
- Event status.
- Client IP address, subject to privacy controls.
- User agent, when available.
- Sanitized failure reason.
- Request ID.
- Trace ID.
- Event timestamp.

Failed login attempts for unknown users may have a null user ID.

Passwords, password hashes, JWT tokens, refresh tokens, and secret keys must never be stored in authentication event records.

## 7. AI Agent Execution Monitoring

LedgerMind contains multiple specialized financial agents, including:

- Expense Analysis Agent.
- Budget Planning Agent.
- Financial Goal Agent.
- Investment Research Agent.
- Financial Advisor Agent.

The `agent_execution_logs` table shall maintain execution history for AI agents and their associated tools.

The following information should be captured:

1. User who initiated the execution, when applicable.
2. Agent name.
3. Execution type (AGENT or TOOL).
4. Parent execution ID.
5. Execution status.
6. Execution start and completion information, according to the finalized schema.
7. Execution duration, where supported.
8. Request and trace correlation.
9. Sanitized execution metadata.
10. Error information, when applicable.

The parent-child relationship shall connect an agent execution with its associated child agent or tool executions.

Sensitive financial information, prompts containing private user data, and raw AI provider credentials must not be copied into operational logs.

## 8. Metrics Specification

Prometheus shall collect numerical metrics that describe the health and performance of LedgerMind.

### 8.1 API Request Metrics

| Metric | Type | Description |
|---|---|---|
| `http_requests_total` | Counter | Total number of HTTP requests. |
| `http_request_duration_seconds` | Histogram | API request processing duration. |
| `http_requests_in_progress` | Gauge | Number of currently active requests. |
| `http_responses_total` | Counter | HTTP responses grouped by status code. |

### 8.2 Error Metrics

| Metric | Type | Description |
|---|---|---|
| `http_errors_total` | Counter | Total number of failed HTTP requests. |
| `application_exceptions_total` | Counter | Number of application exceptions. |
| `database_errors_total` | Counter | Number of database-related failures. |

The error rate shall be calculated using the ratio of failed requests to total requests over a defined time window.

### 8.3 Database Metrics

| Metric | Type | Description |
|---|---|---|
| `db_connections_active` | Gauge | Active database connections. |
| `db_connections_idle` | Gauge | Idle database connections. |
| `db_connections_max` | Gauge | Maximum configured connections in the application pool. |
| `db_connection_errors_total` | Counter | Total database connection failures. |
| `db_query_duration_seconds` | Histogram | Database query execution duration. |

Database metrics should monitor the application's Psycopg connection pool and connectivity to Neon PostgreSQL.

### 8.4 AI Agent Metrics

| Metric | Type | Description |
|---|---|---|
| `agent_executions_total` | Counter | Total AI agent executions. |
| `agent_execution_duration_seconds` | Histogram | Duration of agent executions. |
| `agent_execution_errors_total` | Counter | Number of failed agent executions. |
| `agent_tool_executions_total` | Counter | Total tool executions. |
| `agent_execution_in_progress` | Gauge | Number of currently running agent executions. |
| `agent_timeouts_total` | Counter | Number of agent execution timeouts. |

Metrics should support filtering by agent name, execution type, and outcome.

### 8.5 Metric Design Rules

1. Use descriptive and consistent metric names.
2. Use counters for cumulative event counts.
3. Use gauges for values that increase or decrease.
4. Use histograms for request and execution duration.
5. Avoid high-cardinality labels such as user IDs, request IDs, trace IDs, and email addresses.
6. Use appropriate labels such as HTTP method, endpoint template, status code, agent name, and execution outcome.
7. Record duration measurements in seconds.

## 9. Distributed Tracing Standards

### 9.1 OpenTelemetry Integration

OpenTelemetry shall provide instrumentation for:

- FastAPI incoming HTTP requests.
- Outgoing HTTP requests.
- Database operations through supported Psycopg instrumentation.
- AI agent execution.
- Tool execution.
- External AI provider interactions.

The application shall use trace context propagation to maintain the relationship between operations.

### 9.2 Trace Execution Flow

An example financial advisor request may follow this sequence:

1. Client sends a request to the Financial Advisor API.
2. FastAPI middleware creates or extracts the trace context.
3. Advisor router creates an API request span.
4. Advisor service creates an agent execution span.
5. Agent orchestrator invokes the Expense Analysis Agent.
6. Expense Analysis Agent performs database operations.
7. The agent returns its analysis to the orchestrator.
8. The Financial Advisor Agent generates the final response.
9. The API returns the response to the client.
10. The completed trace is exported to Tempo.

Each operation shall have its own span, linked to its parent operation.

### 9.3 Trace and Log Correlation

Application logs shall include the active trace ID and span ID whenever an active OpenTelemetry context exists.

This allows administrators to move from an error log in Loki to the corresponding distributed trace in Tempo.

## 10. Monitoring Architecture

### 10.1 Prometheus – Metrics Collection

Prometheus shall:

- Scrape metrics exposed by the FastAPI backend.
- Collect API request and response measurements.
- Monitor database connection metrics.
- Monitor AI agent execution metrics.
- Retain time-series measurements according to the configured retention policy.

The metrics endpoint should be protected from unauthorized public access.

### 10.2 Grafana – Monitoring Dashboards

Grafana shall provide centralized dashboards.

The following dashboards are recommended:

**API Performance Dashboard**
- Total API requests.
- Average and percentile response times.
- HTTP error rate.
- Requests grouped by endpoint.

**Database Dashboard**
- Active and idle connections.
- Connection failures.
- Query execution duration.

**AI Agent Dashboard**
- Agent execution count.
- Successful and failed executions.
- Execution duration.
- Tool execution count.
- Timeout frequency.

**Application Health Dashboard**
- Application availability.
- Error frequency.
- Critical events.
- Overall service performance.

### 10.3 Loki – Log Aggregation

Loki shall collect and store structured JSON application logs.

Logs should support filtering using relevant labels such as:

- Service name.
- Environment.
- Log level.

Request IDs and trace IDs should remain structured log fields rather than high-cardinality Loki index labels.

Loki shall support searching and investigating application failures, warnings, and agent execution issues.

### 10.4 Tempo – Trace Collection

Tempo shall receive and store OpenTelemetry distributed traces.

It shall support:

- Viewing complete request execution flows.
- Identifying slow operations.
- Investigating database latency.
- Analyzing AI agent execution paths.
- Correlating traces with application logs.

### 10.5 Relationship Between Logs, Metrics and Traces

| Observability Data | Storage/Platform | Purpose |
|---|---|---|
| Application logs | Loki | Detailed event and error investigation. |
| Metrics | Prometheus | Numerical performance monitoring. |
| Distributed traces | Tempo | Request execution and latency analysis. |
| Dashboards | Grafana | Centralized visualization. |
| Audit records | PostgreSQL | Business and security activity history. |
| Authentication records | PostgreSQL | Authentication activity history. |
| Agent execution records | PostgreSQL | Persistent agent execution history. |

## 11. Optional Application Logs Table

The existing database design includes an optional `application_logs` table.

This table may store selected structured application events when persistent database-based log retention or application-level querying is required.

The table includes:

- `id`
- `level`
- `service_name`
- `logger_name`
- `message`
- `request_id`
- `trace_id`
- `span_id`
- `user_id`
- `endpoint`
- `http_method`
- `status_code`
- `exception_type`
- `metadata`
- `created_at`

Loki shall remain the primary centralized platform for technical log collection and querying.

The `application_logs` table shall not receive every application log by default. If enabled, only selected events should be persisted according to retention and performance requirements.

This table is optional and does not replace `audit_logs`, `authentication_events`, or `agent_execution_logs`.

## 12. Security and Sensitive Data Protection

Observability data may contain operational information associated with user accounts and financial activities. Therefore, strict data protection rules must be followed.

### 12.1 Information That Must Never Be Logged

The following information must never appear in application logs, audit metadata, trace attributes, or metric labels:

1. Plaintext passwords.
2. Password hashes.
3. JWT access tokens.
4. Refresh tokens.
5. Secret keys and API credentials.
6. Database connection strings containing credentials.
7. Complete payment or banking credentials.
8. Raw authentication headers.
9. Private financial statement contents.
10. Sensitive personal information that is not necessary for troubleshooting.

### 12.2 Sanitization Rules

1. Remove or mask sensitive fields before logging request data.
2. Never log complete request bodies for authentication endpoints.
3. Sanitize exception messages before recording them.
4. Avoid exposing internal implementation details in API error responses.
5. Restrict access to Grafana, Loki, Tempo, and Prometheus.
6. Use environment variables for credentials and configuration secrets.
7. Apply appropriate retention and access policies to observability data.
8. Avoid storing raw AI prompts or model responses containing private financial information.

### 12.3 Error Response Standards

The API should return safe and consistent error responses.

Example:

```json
{
  "detail": "An internal server error occurred.",
  "request_id": "a1b2c3d4-1111-2222-3333-444455556666"
}
```

Detailed exception information should remain in protected internal logs rather than being exposed to clients.

## 13. Implementation Boundaries

This issue defines the observability design and standards only.

The following activities are outside the scope of LM-12:

- Installing Prometheus, Grafana, Loki, and Tempo.
- Configuring telemetry exporters and collectors.
- Creating FastAPI logging middleware.
- Implementing OpenTelemetry instrumentation.
- Exposing the Prometheus metrics endpoint.
- Building Grafana dashboards.
- Configuring log and trace retention.
- Deploying monitoring services without Docker.
- Implementing alert notification integrations.

These activities shall be addressed through subsequent implementation issues.

## 14. Conclusion

The LedgerMind observability design establishes a centralized approach for monitoring API performance, database operations, application errors, and AI agent execution.

Structured JSON logging, request correlation, distributed tracing, metrics collection, and database-backed audit records will provide the foundation for identifying failures and investigating system behavior.

Prometheus, Grafana, Loki, Tempo, and OpenTelemetry will work together to improve system visibility while PostgreSQL will maintain important audit, authentication, and agent execution records.

The design also establishes security requirements to prevent sensitive user information, financial data, and authentication credentials from being exposed through observability systems.

---

**End of Observability Design – LedgerMind**
