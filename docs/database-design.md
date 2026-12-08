# LedgerMind – Database Design

**Database:** PostgreSQL  
**Backend:** FastAPI  
**Database Access:** Psycopg with raw SQL queries  
**Schema Version:** v1  
**Status:** Finalized for current development phase

---

## 1. Database Overview

LedgerMind uses PostgreSQL to store user information, financial transactions, budgets, financial goals, investment research, AI financial advisor conversations, and observability records.

The database is divided into six functional areas:

1. Core and Expense Analysis
2. Budget Planning
3. Financial Goals
4. Investment Research
5. Autonomous Financial Advisor
6. Observability

## 2. Core and Expense Analysis

### 2.1 `users`

**Purpose:** Stores user registration and authentication information.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| full_name | VARCHAR(100) | NOT NULL |
| email | VARCHAR(255) | UNIQUE, NOT NULL |
| password_hash | TEXT | NOT NULL |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

### 2.2 `financial_profiles`

**Purpose:** Stores users' financial information and investment risk preferences.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id, UNIQUE |
| monthly_income | NUMERIC(15,2) | DEFAULT 0 |
| risk_profile | VARCHAR(20) | conservative / moderate / aggressive |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

### 2.3 `accounts`

**Purpose:** Stores users' bank accounts, credit cards, UPI wallets, and cash accounts.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| name | VARCHAR(100) | NOT NULL |
| account_type | VARCHAR(30) | bank / credit_card / upi_wallet / cash |
| balance | NUMERIC(15,2) | DEFAULT 0 |
| currency | CHAR(3) | DEFAULT INR |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

### 2.4 `statement_uploads`

**Purpose:** Stores uploaded bank statement information and file processing status.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| account_id | UUID | Nullable FK → accounts.id |
| file_name | VARCHAR(255) | NOT NULL |
| file_type | VARCHAR(10) | CSV / XLSX / PDF |
| file_path | TEXT | NOT NULL |
| upload_status | VARCHAR(20) | pending / processing / completed / failed (LM-07 workflow aligns to `UPLOADED`, `VALIDATING`, `VALIDATED`, `PROCESSING`, `COMPLETED`, `FAILED`, `PARTIALLY_COMPLETED`) |
| total_transactions | INTEGER | DEFAULT 0 |
| uploaded_at | TIMESTAMPTZ | DEFAULT NOW() |

> **LM-07 Alignment Note:** `001_initial_schema.sql` defines `upload_status` as `VARCHAR(20)` without a `CHECK` constraint, accommodating all LM-07 uppercase lifecycle states (`UPLOADED` → `VALIDATING` → `VALIDATED` → `PROCESSING` → `COMPLETED` / `PARTIALLY_COMPLETED` / `FAILED`). Uploaded file size (`file_size`) is validated and returned in the upload response from the multipart payload without altering `statement_uploads`.

### 2.5 `transaction_categories`

**Purpose:** Stores predefined system categories and user-created custom transaction categories.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | Nullable FK → users.id |
| name | VARCHAR(60) | NOT NULL |
| transaction_type | VARCHAR(10) | debit / credit / both |
| is_system | BOOLEAN | DEFAULT FALSE |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

### 2.6 `transactions`

**Purpose:** Stores individual financial transactions, including income and expenses.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| account_id | UUID | FK → accounts.id |
| statement_id | UUID | Nullable FK → statement_uploads.id |
| category_id | UUID | Nullable FK → transaction_categories.id |
| amount | NUMERIC(15,2) | NOT NULL, CHECK > 0 |
| transaction_type | VARCHAR(10) | debit / credit |
| merchant | VARCHAR(255) | Optional |
| description | TEXT | Optional |
| transaction_date | TIMESTAMPTZ | NOT NULL |
| source | VARCHAR(20) | CSV / XLSX / PDF / manual / API |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

### 2.7 `recurring_transactions`

**Purpose:** Stores recurring payment patterns such as subscriptions, rent, and monthly bills.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| account_id | UUID | Nullable FK → accounts.id |
| category_id | UUID | Nullable FK → transaction_categories.id |
| merchant | VARCHAR(255) | Optional |
| amount | NUMERIC(15,2) | NOT NULL |
| frequency | VARCHAR(20) | weekly / monthly / quarterly / yearly |
| next_expected_date | DATE | Optional |
| detection_method | VARCHAR(20) | AI / manual |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

---

## 3. Budget Planning

### 3.1 `budgets`

**Purpose:** Stores users' spending limits for different transaction categories and time periods.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| category_id | UUID | FK → transaction_categories.id |
| limit_amount | NUMERIC(15,2) | NOT NULL |
| period | VARCHAR(20) | weekly / monthly / yearly |
| start_date | DATE | NOT NULL |
| end_date | DATE | Optional |
| alert_threshold | NUMERIC(5,2) | DEFAULT 80 |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

---

## 4. Financial Goals

### 4.1 `financial_goals`

**Purpose:** Stores users' financial goals, target amounts, progress, and priorities.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| title | VARCHAR(150) | NOT NULL |
| description | TEXT | Optional |
| target_amount | NUMERIC(15,2) | NOT NULL |
| current_amount | NUMERIC(15,2) | DEFAULT 0 |
| monthly_contribution | NUMERIC(15,2) | DEFAULT 0 |
| target_date | DATE | Optional |
| priority | SMALLINT | 1 / 2 / 3 |
| status | VARCHAR(20) | active / completed / paused |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

### 4.2 `goal_contributions`

**Purpose:** Stores individual contributions made toward financial goals.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| goal_id | UUID | FK → financial_goals.id |
| amount | NUMERIC(15,2) | NOT NULL |
| contribution_date | TIMESTAMPTZ | NOT NULL |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

---

## 5. Investment Research

### 5.1 `investment_research_notes`

**Purpose:** Stores investment research reports, asset information, market sentiment, and research sources.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| ticker_symbol | VARCHAR(30) | NOT NULL |
| asset_name | VARCHAR(150) | Optional |
| asset_class | VARCHAR(30) | equity / mutual_fund / gold / index |
| sentiment | VARCHAR(20) | bullish / neutral / bearish |
| summary | TEXT | NOT NULL |
| research_source | JSONB | Optional |
| researched_at | TIMESTAMPTZ | DEFAULT NOW() |

---

## 6. Autonomous Financial Advisor

### 6.1 `advisor_sessions`

**Purpose:** Stores individual financial advisor conversation sessions created by users.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| session_title | VARCHAR(200) | Optional |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |
| updated_at | TIMESTAMPTZ | DEFAULT NOW() |

### 6.2 `advisor_messages`

**Purpose:** Stores user messages, assistant responses, and tool execution messages within advisor sessions.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| session_id | UUID | FK → advisor_sessions.id |
| role | VARCHAR(20) | user / assistant / tool |
| content | TEXT | NOT NULL |
| agent_name | VARCHAR(100) | Optional |
| tool_name | VARCHAR(100) | Optional |
| metadata | JSONB | Optional |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

### 6.3 `advisor_insights`

**Purpose:** Stores personalized financial insights, alerts, and recommendations generated by the autonomous financial advisor.

| Field | Data Type | Constraint |
|---|---|---|
| id | UUID | Primary Key |
| user_id | UUID | FK → users.id |
| source_module | VARCHAR(30) | expense / budget / investment / goal |
| insight_type | VARCHAR(40) | Insight category |
| title | VARCHAR(200) | NOT NULL |
| description | TEXT | Optional |
| recommendation | TEXT | NOT NULL |
| action_payload | JSONB | Optional |
| status | VARCHAR(20) | new / dismissed / approved / completed |
| created_at | TIMESTAMPTZ | DEFAULT NOW() |

---

# 7. Observability Tables

These tables track user activities, authentication events, AI agent execution, statement processing, and application events.

## 7.1 `audit_logs`

**Purpose:** Records important actions performed by users, administrators, or system processes.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique audit record ID |
| actor_user_id | UUID | FK → users.id, NULL allowed | User who performed the action |
| actor_type | VARCHAR(30) | NOT NULL | USER, ADMIN, SYSTEM |
| action | VARCHAR(100) | NOT NULL | Action performed, e.g. CREATE_TRANSACTION |
| resource_type | VARCHAR(50) | NOT NULL | Resource affected, e.g. TRANSACTION |
| resource_id | UUID | NULL allowed | ID of the affected resource |
| request_id | UUID | NULL allowed | Identifies the API request |
| trace_id | VARCHAR(64) | NULL allowed | Connects the event to a distributed trace |
| outcome | VARCHAR(20) | NOT NULL | SUCCESS, FAILURE, DENIED |
| metadata | JSONB | NULL allowed | Additional action details |
| created_at | TIMESTAMP WITH TIME ZONE | NOT NULL | When the action occurred |

**Example:** A user deletes a financial transaction. An audit record captures who deleted it, which transaction was affected, and whether the operation succeeded.

## 7.2 `authentication_events`

**Purpose:** Maintains the history of authentication-related activities.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique event ID |
| user_id | UUID | FK → users.id, NULL allowed | User associated with the event |
| event_type | VARCHAR(50) | NOT NULL | LOGIN, LOGOUT, TOKEN_REFRESH, PASSWORD_RESET |
| status | VARCHAR(20) | NOT NULL | SUCCESS, FAILURE, DENIED |
| ip_address | INET | NULL allowed | Client IP address |
| user_agent | TEXT | NULL allowed | Browser/device information |
| failure_reason | VARCHAR(255) | NULL allowed | Reason for authentication failure |
| request_id | UUID | NULL allowed | API request identifier |
| trace_id | VARCHAR(64) | NULL allowed | Distributed trace identifier |
| created_at | TIMESTAMP WITH TIME ZONE | NOT NULL | Event timestamp |

**Example:** A user attempts to log in with an incorrect password. The system records the failed attempt without storing the password.

## 7.3 `agent_execution_logs`

**Purpose:** Tracks the execution of AI agents and their tools within LedgerMind.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique execution log ID |
| user_id | UUID | FK → users.id, NULL allowed | User who initiated execution |
| agent_name | VARCHAR(100) | NOT NULL | Name of the executing agent |
| execution_type | VARCHAR(30) | NOT NULL | AGENT or TOOL |
| parent_execution_id | UUID | Self FK, NULL allowed | Parent execution ID |
| status | VARCHAR(20) | NOT NULL | RUNNING, SUCCESS, FAILED |
| trace_id | VARCHAR(64) | NULL allowed | Connects execution to OpenTelemetry trace |
| started_at | TIMESTAMP WITH TIME ZONE | NOT NULL | Execution start time |
| completed_at | TIMESTAMP WITH TIME ZONE | NULL allowed | Execution completion time |
| duration_ms | BIGINT | NULL allowed | Execution duration in milliseconds |
| error_code | VARCHAR(100) | NULL allowed | Error identifier |
| error_message | TEXT | NULL allowed | Sanitized error description |
| metadata | JSONB | NULL allowed | Additional execution information |

**Execution example:**

A user asks: "Analyze my monthly expenses."

| Agent Name | Execution Type | Status |
|---|---|---|
| Financial Advisor | AGENT | SUCCESS |
| Transaction Analyzer | AGENT | SUCCESS |
| Budget Analyzer | TOOL | SUCCESS |
| Report Generator | AGENT | SUCCESS |

All related executions can share the same `trace_id`, while `parent_execution_id` establishes their execution hierarchy.

## 7.4 `statement_processing_logs`

**Purpose:** Tracks each processing stage when a user uploads a bank statement.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique processing log ID |
| statement_upload_id | UUID | FK → statement_uploads.id, NOT NULL | Associated statement upload |
| stage | VARCHAR(50) | NOT NULL | Processing stage |
| status | VARCHAR(20) | NOT NULL | STARTED, SUCCESS, FAILED |
| total_records | INTEGER | DEFAULT 0 | Total records processed |
| successful_records | INTEGER | DEFAULT 0 | Successfully processed records |
| failed_records | INTEGER | DEFAULT 0 | Failed records |
| started_at | TIMESTAMP WITH TIME ZONE | NOT NULL | Processing start time |
| completed_at | TIMESTAMP WITH TIME ZONE | NULL allowed | Processing completion time |
| error_message | TEXT | NULL allowed | Sanitized processing error |
| created_at | TIMESTAMP WITH TIME ZONE | NOT NULL | Log creation timestamp |

**Possible processing stages:**

- `FILE_VALIDATION`
- `DATA_EXTRACTION`
- `DATA_NORMALIZATION`
- `DUPLICATE_CHECK`
- `TRANSACTION_IMPORT`

## 7.5 `application_logs`

**Purpose:** Stores application log events, including severity, service, request and trace correlation, HTTP information, and exception details.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique application log ID |
| level | VARCHAR(20) | NOT NULL | DEBUG, INFO, WARNING, ERROR, CRITICAL |
| service_name | VARCHAR(100) | NOT NULL | Name of the service generating the log |
| logger_name | VARCHAR(150) | NULL allowed | Python logger or module name |
| message | TEXT | NOT NULL | Description of the application event |
| request_id | UUID | NULL allowed | Identifies the API request |
| trace_id | VARCHAR(64) | NULL allowed | Links the log to a distributed trace |
| span_id | VARCHAR(32) | NULL allowed | Identifies the specific trace span |
| user_id | UUID | FK → users.id, NULL allowed | User associated with the event, if applicable |
| endpoint | VARCHAR(255) | NULL allowed | API endpoint associated with the event |
| http_method | VARCHAR(10) | NULL allowed | GET, POST, PUT, PATCH, DELETE |
| status_code | INTEGER | NULL allowed | HTTP response status code |
| exception_type | VARCHAR(150) | NULL allowed | Exception class name |
| metadata | JSONB | NULL allowed | Additional structured log information |
| created_at | TIMESTAMP WITH TIME ZONE | NOT NULL | Log creation timestamp |

---
## 8. Role-Based Access Control (RBAC)

These tables define roles, permissions, and the relationships used to assign roles to users and permissions to roles.

### 8.1 `roles`

**Purpose:** Defines the roles that can be assigned to users in LedgerMind.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique role ID |
| name | VARCHAR(50) | UNIQUE, NOT NULL | Name of the role |
| description | TEXT | NULL allowed | Description of the role |
| created_at | TIMESTAMPTZ | DEFAULT NOW() | Role creation timestamp |

### 8.2 `permissions`

**Purpose:** Defines the individual actions that can be granted to roles.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique permission ID |
| name | VARCHAR(100) | UNIQUE, NOT NULL | Name of the permission |
| resource | VARCHAR(50) | NOT NULL | Resource the permission applies to |
| action | VARCHAR(50) | NOT NULL | Action allowed on the resource |
| description | TEXT | NULL allowed | Description of the permission |
| created_at | TIMESTAMPTZ | DEFAULT NOW() | Permission creation timestamp |

### 8.3 `user_roles`

**Purpose:** Maps users to the roles assigned to them.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique user-role assignment ID |
| user_id | UUID | FK → users.id, NOT NULL | User receiving the role |
| role_id | UUID | FK → roles.id, NOT NULL | Role assigned to the user |
| assigned_at | TIMESTAMPTZ | DEFAULT NOW() | When the role was assigned |

### 8.4 `role_permissions`

**Purpose:** Maps permissions to roles, defining what each role is allowed to do.

| Field Name | Data Type | Constraints | Description |
|---|---|---|---|
| id | UUID | Primary Key | Unique role-permission assignment ID |
| role_id | UUID | FK → roles.id, NOT NULL | Role receiving the permission |
| permission_id | UUID | FK → permissions.id, NOT NULL | Permission granted to the role |
| created_at | TIMESTAMPTZ | DEFAULT NOW() | When the permission was assigned |

---

# 9. Database Relationships

| Parent Table | Child Table | Relationship |
|---|---|---|
| users | financial_profiles | One-to-one |
| users | accounts | One-to-many |
| users | statement_uploads | One-to-many |
| users | transaction_categories | One-to-many |
| users | transactions | One-to-many |
| users | recurring_transactions | One-to-many |
| users | budgets | One-to-many |
| users | financial_goals | One-to-many |
| users | investment_research_notes | One-to-many |
| users | advisor_sessions | One-to-many |
| users | advisor_insights | One-to-many |
| users | audit_logs | One-to-many |
| users | authentication_events | One-to-many |
| users | agent_execution_logs | One-to-many |
| users | application_logs | One-to-many |
| accounts | transactions | One-to-many |
| accounts | statement_uploads | One-to-many |
| accounts | recurring_transactions | One-to-many |
| statement_uploads | transactions | One-to-many |
| transaction_categories | transactions | One-to-many |
| transaction_categories | recurring_transactions | One-to-many |
| transaction_categories | budgets | One-to-many |
| financial_goals | goal_contributions | One-to-many |
| advisor_sessions | advisor_messages | One-to-many |
| agent_execution_logs | agent_execution_logs | Self-referencing parent-child relationship |
| users | user_roles | One-to-many |
| roles | user_roles | One-to-many |
| roles | role_permissions | One-to-many |
| permissions | role_permissions | One-to-many |
---

# 10. Database Implementation Guidelines

1. Use PostgreSQL as the relational database.
2. Use Psycopg to connect FastAPI with PostgreSQL.
3. Execute raw SQL using parameterized queries.
4. Maintain database migration scripts in `backend/app/db/migrations/`.
5. Use UUID values for primary keys.
6. Use `TIMESTAMPTZ` for timestamp fields as specified.
7. Store password hashes, never plaintext passwords.
8. Never store access tokens, refresh tokens, or credentials in logs.
9. Enforce user ownership checks when accessing financial records.
10. Protect audit records from unauthorized modification or deletion.
11. Avoid storing sensitive statement contents in observability metadata.

---

# 11. Items to Confirm Before SQL Migration

The following points need confirmation before the team writes the final SQL migration scripts. They are not changes to the finalized table design.

1. **`import_batches` reference:** `statement_processing_logs.import_batch_id` references `import_batches.id`, but the business table list currently contains `statement_uploads`, not `import_batches`. Confirm whether `import_batches` is an additional table or whether the foreign key should reference `statement_uploads`.
2. **Application logs:** Confirm whether `application_logs` will be stored in PostgreSQL, sent to Loki, or retained selectively in both.
3. **UUID generation:** Decide whether UUIDs will be generated by the application or PostgreSQL.
4. **Foreign key deletion rules:** Define `ON DELETE` behavior for foreign keys.
5. **Allowed values:** Decide whether values such as `status`, `frequency`, `transaction_type`, and `risk_profile` will be enforced through PostgreSQL CHECK constraints.
6. **Indexes:** Identify indexes for frequently queried user IDs, foreign keys, dates, statuses, request IDs, and trace IDs.

These decisions should be documented before finalizing the migration scripts.

---

**End of Database Design – LedgerMind Schema v1**
