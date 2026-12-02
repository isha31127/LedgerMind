# LedgerMind – User Stories and Acceptance Criteria

> **Document type:** Product backlog  
> **Project:** LedgerMind – AI-powered personal finance management and financial advisor  
> **Backlog status:** Proposed MVP backlog  
> **Estimation unit:** Team effort hours; estimates are initial planning assumptions

## 1. Purpose

This document defines the functional user stories, acceptance criteria, authorization expectations, and cross-cutting logging requirements for LedgerMind. Stories are grouped into epics so the team can create GitHub Issues or Projects items from them.

A story is considered complete only when its acceptance criteria pass, the required authorization and ownership checks are in place, and automated tests cover the important success and failure paths.

## 2. Roles and actors

| Actor | Description |
|---|---|
| Guest | Unauthenticated visitor who can register or log in |
| User | Authenticated person managing their own financial data |
| Admin | Authorized platform administrator |
| System / Agent | Non-human service identity used by background jobs or AI tools; it is not an interactive user role |

**Authorization rule:** A permission such as `transaction:read` is not sufficient by itself to read any transaction. The service must also verify that the record belongs to the authenticated user, unless a specific, separately authorized administrative operation applies.

## 3. Priority definitions

- **P0 – Must have:** Required for a secure and usable MVP.
- **P1 – Should have:** Important core functionality after P0 foundations.
- **P2 – Could have:** Advanced capability or enhancement that can follow the first MVP.

## 4. Epic 1 – Authentication and access control

### US-01 – User registration

**As a** guest, **I want** to register an account, **so that** I can use LedgerMind.

**Priority:** P0

**Acceptance criteria**
- [ ] Registration validates required name, email and password fields.
- [ ] Email uniqueness is enforced; duplicate registration receives a safe, understandable error.
- [ ] Password is stored using a suitable password-hashing algorithm; plaintext is never stored.
- [ ] A new account receives the default `USER` role through a trusted server-side process.
- [ ] The client cannot assign itself the `ADMIN` role.
- [ ] Registration success/failure is handled without exposing internal database details.

### US-02 – Secure login

**As a** registered user, **I want** to log in, **so that** I can access my financial workspace.

**Priority:** P0

**Acceptance criteria**
- [ ] The system verifies the submitted credentials against the stored password hash.
- [ ] Successful login returns a short-lived access token and a refresh-token mechanism.
- [ ] A hashed refresh token/session record is stored in `user_sessions`.
- [ ] Successful and failed attempts are recorded in `authentication_events`.
- [ ] Invalid credentials do not reveal whether the email or password was incorrect.
- [ ] Repeated failed attempts can be rate-limited or temporarily blocked.

### US-03 – Refresh and revoke sessions

**As a** user, **I want** to refresh or end my session, **so that** I can maintain and control authenticated access.

**Priority:** P0

**Acceptance criteria**
- [ ] Refresh-token rotation is implemented; only a valid active refresh token can be exchanged.
- [ ] Only a hash of the refresh token is persisted.
- [ ] Logout revokes the relevant session.
- [ ] Revoked, expired or reused refresh tokens are rejected.
- [ ] Token refresh and revocation events are recorded.

### US-04 – View and update profile

**As a** user, **I want** to view and update permitted profile information, **so that** my account details remain accurate.

**Priority:** P0

**Acceptance criteria**
- [ ] A user can retrieve only their own profile through the normal user API.
- [ ] Only permitted fields can be changed.
- [ ] Email changes, if supported, follow a verified update flow.
- [ ] Password hashes, tokens and internal security fields are never returned.

### US-05 – Assign roles and permissions

**As an** authorized administrator, **I want** role assignments and permission mappings to be managed safely, **so that** access follows job responsibilities.

**Priority:** P0

**Acceptance criteria**
- [ ] The system supports the initial `USER` and `ADMIN` roles.
- [ ] Roles and permissions are stored in `roles` and `permissions`.
- [ ] User-role assignments are stored in `user_roles`.
- [ ] Role-permission mappings are stored in `role_permissions`.
- [ ] Only authorized administrative workflows can grant or revoke privileged roles.
- [ ] Role changes are audited with actor, target, action, outcome and timestamp.

### US-06 – Enforce permissions and ownership

**As a** system, **I want** every protected operation to enforce permissions and record ownership, **so that** users cannot access each other's financial data.

**Priority:** P0

**Acceptance criteria**
- [ ] Protected endpoints require a valid authenticated identity.
- [ ] Each endpoint declares or checks its required permission.
- [ ] User-owned records are queried and modified within the authenticated user's scope.
- [ ] A user cannot access another user's account, transaction, statement, budget, goal, research note, advisor session or insight by changing an ID.
- [ ] Unauthorized requests return an appropriate 401/403 or non-disclosing 404 response according to the API policy.
- [ ] Cross-user access attempts are covered by automated tests and recorded as security/audit events where appropriate.

## 5. Epic 2 – Financial profile and account management

### US-07 – Create financial profile

**As a** user, **I want** to save my monthly income and risk profile, **so that** LedgerMind can provide relevant financial analysis.

**Priority:** P0

**Acceptance criteria**
- [ ] Monthly income cannot be negative.
- [ ] Risk profile is restricted to `conservative`, `moderate` or `aggressive` when provided.
- [ ] A user can access only their own financial profile.
- [ ] Default income behavior follows the database schema.

### US-08 – Add a financial account

**As a** user, **I want** to add my bank, credit-card, UPI-wallet or cash account, **so that** I can organize financial activity.

**Priority:** P0

**Acceptance criteria**
- [ ] Supported account types are validated.
- [ ] Name is required.
- [ ] Currency is stored as a three-character currency code; the default is INR.
- [ ] Balance and currency precision are validated.
- [ ] Account ownership is set from the authenticated user, not trusted from an arbitrary client-supplied owner ID.

### US-09 – View account balances

**As a** user, **I want** to view my accounts and balances, **so that** I can understand my recorded financial position.

**Priority:** P0

**Acceptance criteria**
- [ ] Only the user's own accounts are displayed.
- [ ] Each account shows its type, currency and recorded balance.
- [ ] Totals are not combined across different currencies without an explicit conversion rate and conversion timestamp.
- [ ] The UI distinguishes stored account balance from a balance calculated from transactions, if both are shown.

### US-10 – Update or remove an account

**As a** user, **I want** to update or remove an account I own, **so that** my account list stays accurate.

**Priority:** P1

**Acceptance criteria**
- [ ] The user can update only permitted account fields.
- [ ] A user cannot update or delete another user's account.
- [ ] Deletion behavior is explicit when transactions or statements reference the account; unsafe cascading deletion is prevented.
- [ ] Successful changes are audit logged.

## 6. Epic 3 – Transaction management and statement imports

### US-11 – Add a manual transaction

**As a** user, **I want** to record an income or expense manually, **so that** my financial history is complete.

**Priority:** P0

**Acceptance criteria**
- [ ] Amount must be greater than zero.
- [ ] Transaction type is `debit` or `credit`.
- [ ] Transaction date is required.
- [ ] The selected account must belong to the authenticated user.
- [ ] A selected custom category must belong to the user; a system category may be shared.
- [ ] Source is recorded as `manual`.
- [ ] Creation success/failure is audit logged.

### US-12 – Upload a bank statement

**As a** user, **I want** to upload a supported bank statement, **so that** transactions can be imported with less manual work.

**Priority:** P0

**Acceptance criteria**
- [ ] Supported formats are CSV, XLSX and PDF.
- [ ] File size, extension and content type are validated; the client-provided MIME type alone is not trusted.
- [ ] The file is stored in private storage, not a public web directory.
- [ ] The original file name, storage path/key, type, owner and status are recorded in `statement_uploads`.
- [ ] If an account is selected, it must belong to the user.
- [ ] Upload status starts as `pending` and moves through processing states.

### US-13 – Parse and normalize a statement

**As a** user, **I want** uploaded statement rows to be parsed and normalized, **so that** they can be stored consistently as transactions.

**Priority:** P0

**Acceptance criteria**
- [ ] A background job processes the uploaded file.
- [ ] Parsing supports the documented formats and templates selected for the MVP.
- [ ] Dates, amounts, debit/credit direction and descriptions are normalized to the application schema.
- [ ] Invalid rows are reported without silently importing corrupted values.
- [ ] Processing stages and counts are recorded in `statement_processing_logs`.
- [ ] Overall upload status and total transaction count are updated in `statement_uploads`.

### US-14 – Detect potential duplicate transactions

**As a** user, **I want** likely duplicate imported transactions to be identified, **so that** my spending data is not double-counted.

**Priority:** P1

**Acceptance criteria**
- [ ] A documented duplicate-matching rule is used (for example, account, date, amount and normalized description/reference).
- [ ] The system distinguishes confirmed duplicates from uncertain matches.
- [ ] Duplicate candidates are not silently imported twice.
- [ ] Deduplication outcome is recorded in processing logs.

### US-15 – Categorize transactions

**As a** user, **I want** to classify transactions using system or custom categories, **so that** spending can be analyzed by category.

**Priority:** P0

**Acceptance criteria**
- [ ] Transaction category type supports `debit`, `credit` or `both`.
- [ ] System categories have `is_system = TRUE` and no user owner.
- [ ] Custom categories have `is_system = FALSE` and a user owner.
- [ ] System category names are unique case-insensitively.
- [ ] Custom category names are unique case-insensitively per user.
- [ ] Users cannot edit or delete shared system categories unless authorized as an administrator.

### US-16 – Search and filter transactions

**As a** user, **I want** to search and filter my transactions, **so that** I can find financial activity quickly.

**Priority:** P0

**Acceptance criteria**
- [ ] Results are restricted to the authenticated user's transactions.
- [ ] Filters include date range, account, category and debit/credit type where applicable.
- [ ] Results support pagination and deterministic sorting.
- [ ] Invalid date ranges and filter values are rejected with useful validation errors.

### US-17 – Manage recurring transactions

**As a** user, **I want** to identify and manage recurring transactions, **so that** regular payments and income can be tracked.

**Priority:** P1

**Acceptance criteria**
- [ ] Frequency supports weekly, monthly, quarterly and yearly.
- [ ] Detection method is `AI` or `manual`.
- [ ] Amount must be greater than zero.
- [ ] Optional account and category must be valid and correctly owned.
- [ ] Users can review and correct detected recurring records.
- [ ] A detected pattern is not automatically treated as a completed transaction.

## 7. Epic 4 – Budget planning

### US-18 – Create a budget

**As a** user, **I want** to create a category-based budget, **so that** I can plan my spending.

**Priority:** P0

**Acceptance criteria**
- [ ] Budget limit must be greater than zero.
- [ ] Period is weekly, monthly or yearly.
- [ ] Start date is required; end date is optional and cannot precede start date.
- [ ] Alert threshold is between 0 and 100; default is 80.
- [ ] Category must be valid and usable by the user.

### US-19 – Monitor budget utilization

**As a** user, **I want** to see actual spending against my budget, **so that** I can understand how much remains.

**Priority:** P0

**Acceptance criteria**
- [ ] Spending is calculated from eligible transactions in the budget period and category.
- [ ] Debit/expense treatment is consistent and documented.
- [ ] Remaining amount and utilization percentage are calculated correctly.
- [ ] Refunds, credits, deleted records and currency differences follow documented rules.
- [ ] The user sees only their own budget and transaction data.

### US-20 – Receive budget alerts

**As a** user, **I want** to be alerted when spending reaches my configured threshold, **so that** I can respond before exceeding my budget.

**Priority:** P1

**Acceptance criteria**
- [ ] The configured threshold is evaluated when relevant transactions are added or updated, or by a scheduled job.
- [ ] The alert identifies the budget period and utilization.
- [ ] Duplicate alerts for the same threshold crossing are controlled.
- [ ] The alert is informational and does not change financial records.

### US-21 – View budget reports

**As a** user, **I want** to view spending reports, **so that** I can compare planned and actual expenses.

**Priority:** P1

**Acceptance criteria**
- [ ] Reports show category-wise planned and actual spending.
- [ ] Weekly, monthly and yearly views are supported where data exists.
- [ ] Date ranges and currency are clearly displayed.
- [ ] Empty periods are handled without misleading totals.

## 8. Epic 5 – Financial goals

### US-22 – Create a financial goal

**As a** user, **I want** to create a savings or financial goal, **so that** I can plan toward a target.

**Priority:** P1

**Acceptance criteria**
- [ ] Goal title is required.
- [ ] Target amount must be greater than zero.
- [ ] Current amount and monthly contribution cannot be negative.
- [ ] Priority is 1, 2 or 3.
- [ ] Status is active, completed or paused.
- [ ] Goal date is optional.

### US-23 – Record a goal contribution

**As a** user, **I want** to record a contribution to a goal, **so that** I can track progress over time.

**Priority:** P1

**Acceptance criteria**
- [ ] Contribution amount must be greater than zero.
- [ ] Contribution date is required.
- [ ] The goal must belong to the authenticated user.
- [ ] Contribution and goal progress are updated consistently in a database transaction.
- [ ] Contribution history is retained.

### US-24 – View goal progress

**As a** user, **I want** to view my goal progress, **so that** I can understand the amount saved and amount remaining.

**Priority:** P1

**Acceptance criteria**
- [ ] Progress is derived from valid contribution records or a consistently maintained total.
- [ ] Remaining amount is not shown as negative; overfunding is handled explicitly.
- [ ] Completion percentage is capped or labeled clearly if contributions exceed the target.
- [ ] Only the goal owner can view its contribution details.

### US-25 – Pause or complete a goal

**As a** user, **I want** to change a goal's status, **so that** I can reflect changes in my plans.

**Priority:** P1

**Acceptance criteria**
- [ ] Only the goal owner or a separately authorized process can change status.
- [ ] Supported statuses are active, paused and completed.
- [ ] A goal is not automatically marked complete without the documented completion rule.
- [ ] The change is audit logged.

## 9. Epic 6 – Investment research

### US-26 – Request investment research

**As a** user, **I want** to request research on an asset, **so that** I can review relevant information before making my own decision.

**Priority:** P2

**Acceptance criteria**
- [ ] Ticker symbol is required and normalized.
- [ ] Asset class, when identified, is restricted to equity, mutual fund, gold or index.
- [ ] Research uses configured and permitted data providers.
- [ ] Data retrieval errors and unavailable data are disclosed.

### US-27 – View research summary and sources

**As a** user, **I want** to receive a concise research summary with sources, **so that** I can inspect the evidence.

**Priority:** P2

**Acceptance criteria**
- [ ] Summary is stored in `investment_research_notes`.
- [ ] Source metadata is stored where available.
- [ ] Research timestamp is recorded.
- [ ] Retrieved facts are distinguished from model-generated interpretation.
- [ ] A source or retrieval timestamp is displayed for time-sensitive information.

### US-28 – Review market sentiment

**As a** user, **I want** to see a sentiment classification, **so that** I can understand the tone of the retrieved research.

**Priority:** P2

**Acceptance criteria**
- [ ] Sentiment is bullish, neutral or bearish when a classification is produced.
- [ ] The summary explains the evidence behind the classification.
- [ ] The system communicates uncertainty and does not describe sentiment as a guaranteed price prediction.
- [ ] Missing or contradictory evidence is disclosed.

### US-29 – Retrieve previous research

**As a** user, **I want** to view my previous research notes, **so that** I can revisit earlier analysis.

**Priority:** P2

**Acceptance criteria**
- [ ] Research history is restricted to its owner.
- [ ] Results can be filtered by ticker and date.
- [ ] Each record shows the research timestamp and available source metadata.

## 10. Epic 7 – AI financial advisor

### US-30 – Create advisor sessions and chat

**As a** user, **I want** to start an advisor conversation and send messages, **so that** I can ask questions about my finances.

**Priority:** P1

**Acceptance criteria**
- [ ] A session is created for the authenticated user.
- [ ] User and assistant messages are saved in `advisor_messages`.
- [ ] Message role is restricted to user, assistant or tool.
- [ ] A user cannot read or append messages to another user's session.
- [ ] The API handles model/provider failures without losing the submitted user message.

### US-31 – Use authorized financial context

**As a** user, **I want** the advisor to use my relevant financial context, **so that** its answers reflect my recorded data.

**Priority:** P1

**Acceptance criteria**
- [ ] The advisor retrieves only the minimum relevant data needed for the request.
- [ ] Every database tool enforces user ownership independently of the prompt.
- [ ] The advisor distinguishes stored facts from estimates or assumptions.
- [ ] Missing, stale or incomplete records are disclosed.

### US-32 – Coordinate specialized agents and tools

**As a** system, **I want** to route requests to specialized agents and approved tools, **so that** complex questions can be handled in steps.

**Priority:** P2

**Acceptance criteria**
- [ ] The orchestrator selects an appropriate agent or tool based on the request.
- [ ] Each tool has an explicit input schema and permission scope.
- [ ] Tool results are validated before being used in a final response.
- [ ] Agent and tool executions share a trace ID.
- [ ] Execution status, duration and safe error details are recorded in `agent_execution_logs`.
- [ ] Tool failure is handled without fabricating a successful result.

### US-33 – Generate and store financial insights

**As a** user, **I want** personalized insights based on my available financial data, **so that** I can identify useful actions to consider.

**Priority:** P2

**Acceptance criteria**
- [ ] Insight source module is one of expense, budget, investment or goal.
- [ ] Each insight includes a title and recommendation.
- [ ] The insight explains relevant supporting data and limitations.
- [ ] The insight is stored in `advisor_insights` with an initial status of `new`.
- [ ] Insights are visible only to their owner.

### US-34 – Approve or dismiss an insight

**As a** user, **I want** to approve or dismiss an advisor recommendation, **so that** I remain in control of decisions.

**Priority:** P2

**Acceptance criteria**
- [ ] The user can update only their own insight.
- [ ] Supported statuses include new, dismissed, approved and completed.
- [ ] Approval records user intent but does not itself execute a payment, transfer or trade.
- [ ] Any future consequential action has a separate confirmation, authorization and audit workflow.

## 11. Epic 8 – Logging, auditing and monitoring

### LOG-01 – Application diagnostics

**As a** developer/operator, **I want** structured application logs, **so that** application failures can be diagnosed.

**Priority:** P0

**Acceptance criteria**
- [ ] Logs use consistent levels: DEBUG, INFO, WARNING, ERROR and CRITICAL.
- [ ] Logs include timestamp, service/logger name and request ID where applicable.
- [ ] Exceptions include safe diagnostic context.
- [ ] Passwords, tokens, secret keys and full statement contents are redacted or excluded.
- [ ] High-volume diagnostics can be sent to a centralized logging platform.

### LOG-02 – Authentication event history

**As a** security operator, **I want** authentication events recorded, **so that** suspicious access activity can be investigated.

**Priority:** P0

**Acceptance criteria**
- [ ] Successful and failed logins, logout, token refresh/revocation and relevant password-reset events are recorded.
- [ ] Outcome is success, failure or blocked.
- [ ] IP address, user agent and request ID are recorded when available and permitted.
- [ ] Credentials and raw tokens are never stored in the event record.

### LOG-03 – Audit important actions

**As a** system owner, **I want** important user and administrator actions audited, **so that** changes are attributable.

**Priority:** P0

**Acceptance criteria**
- [ ] Audit records capture actor, action, resource type, resource ID, outcome and timestamp.
- [ ] Request ID and safe metadata are included where available.
- [ ] Important create, update, delete, role-change and denied-access operations are audited.
- [ ] Normal application and administrator roles cannot update or delete historical audit records.
- [ ] Audit access is restricted.

### LOG-04 – Agent execution tracing

**As a** developer/operator, **I want** agent and tool executions traced, **so that** multi-agent workflows can be debugged.

**Priority:** P1

**Acceptance criteria**
- [ ] Each advisor request has a trace ID.
- [ ] Agent and tool steps record execution kind, name, status, start/end time and duration.
- [ ] Parent execution IDs are used for nested calls where applicable.
- [ ] Failures record safe error codes/messages.
- [ ] Logs do not contain unnecessary personal financial data or raw secrets.

### LOG-05 – Statement processing history

**As a** user/support operator, **I want** each statement processing stage recorded, **so that** import failures can be identified.

**Priority:** P0

**Acceptance criteria**
- [ ] Validation, parsing, normalization, deduplication and import stages can be recorded.
- [ ] Each record is linked to its statement upload.
- [ ] Status and record counts are stored.
- [ ] Error details identify failed processing without exposing the original statement content unnecessarily.

### LOG-06 – View operational logs

**As an** authorized administrator, **I want** to search operational logs, **so that** I can investigate system health and errors.

**Priority:** P1

**Acceptance criteria**
- [ ] Only users with the required operational permission can view logs.
- [ ] Logs can be filtered by time range, level, event type, service or trace/request ID as supported by the log store.
- [ ] Access to logs is itself controlled and auditable.
- [ ] User-facing views do not expose secrets or unrelated users' financial details.

### LOG-07 – Protect sensitive log data

**As a** system owner, **I want** sensitive values excluded or redacted from logs, **so that** logging does not create a privacy or security vulnerability.

**Priority:** P0

**Acceptance criteria**
- [ ] Passwords, access tokens, refresh tokens, API keys and secrets are never logged.
- [ ] Full bank account numbers and raw statement contents are not logged.
- [ ] Log metadata is allowlisted or sanitized before storage.
- [ ] Redaction behavior is covered by automated tests.

### LOG-08 – Retention and integrity controls

**As a** system owner, **I want** retention and integrity rules for logs, **so that** records remain trustworthy and storage is controlled.

**Priority:** P1

**Acceptance criteria**
- [ ] Audit logs are append-only for ordinary application identities.
- [ ] Retention periods are documented for authentication, audit, agent and application logs.
- [ ] Archival and deletion are performed only by controlled processes.
- [ ] Database and log backups follow the project's recovery policy.

## 12. Epic 9 – Testing and deployment

### QA-01 – Unit tests

**As a** developer, **I want** services and validation rules covered by unit tests, **so that** changes do not silently break business rules.

**Priority:** P0

**Acceptance criteria**
- [ ] Tests cover positive and negative validation cases for core services.
- [ ] Tests do not depend on production data or real credentials.
- [ ] External providers are mocked or replaced with test doubles.

### QA-02 – API integration tests

**As a** developer, **I want** API flows tested against a test database, **so that** routers, services and repositories work together.

**Priority:** P0

**Acceptance criteria**
- [ ] Authentication, accounts, transactions, budgets and goals have integration coverage.
- [ ] Database state is isolated/reset between tests.
- [ ] Failure responses and validation errors are asserted.

### QA-03 – RBAC and data-isolation tests

**As a** project owner, **I want** authorization tests, **so that** private financial data cannot be accessed across users.

**Priority:** P0

**Acceptance criteria**
- [ ] A normal user cannot access admin endpoints.
- [ ] A user cannot read, update or delete another user's resources by changing IDs.
- [ ] Missing and expired permissions are rejected.
- [ ] Agent/service identities are restricted to their allowed tools and data scope.

### QA-04 – End-to-end and deployment checks

**As a** team, **I want** the MVP deployed with health checks and configuration validation, **so that** the system can be demonstrated reliably.

**Priority:** P1

**Acceptance criteria**
- [ ] A documented environment setup is available.
- [ ] Secrets are supplied through environment configuration or a secret manager.
- [ ] Database migrations run in a controlled deployment step.
- [ ] Health/readiness checks cover required dependencies.
- [ ] A tested backup/restore approach is documented for the database.

## 13. Suggested MVP acceptance scope

For a time-boxed first delivery, prioritize:

1. Authentication, sessions, RBAC and cross-user ownership checks.
2. Financial profile and accounts.
3. Manual transactions, basic categories and transaction history.
4. One or more documented statement formats with processing status.
5. Basic budgets and goal tracking.
6. Audit and authentication event logging from the beginning.
7. A constrained advisor proof of concept using read-only tools and trace logging.

Advanced investment analytics, broad bank-statement template coverage, fully autonomous workflows, production-grade observability and deployment hardening may require follow-up iterations.

## 14. Initial 40 team-hour planning baseline

This is an **MVP planning allocation**, not a guarantee that every P1/P2 story above can be delivered in 40 hours. It represents estimated combined team effort. Re-estimate after confirming team size, existing code, UI scope, integrations and statement formats.

| Work package | Planned team hours | Expected outcome |
|---|---:|---|
| Requirements and schema/migration setup | 3 | Confirm scope, create initial migrations |
| Authentication, sessions and RBAC foundation | 6 | Register/login, session handling, permission and ownership checks |
| Accounts and manual transaction management | 6 | Core account and transaction CRUD |
| Basic statement upload and processing | 5 | One agreed format/template, background processing and status logs |
| Budget and goal MVP | 5 | Basic create/read/update and calculations |
| Investment research integration | 4 | One data source and source-backed research summary |
| Advisor orchestration proof of concept | 5 | One constrained agent workflow with read-only tools |
| Audit, agent and error logging | 3 | Critical event and trace coverage |
| Integration testing and demo deployment | 3 | Core tests, configuration and demo environment |
| **Total** | **40** | **Time-boxed MVP baseline** |

### 14.1 Suggested hour checkpoints

| Elapsed team effort | Checkpoint |
|---:|---|
| H00–H03 | Scope and schema setup |
| H03–H09 | Authentication, RBAC and session foundation |
| H09–H15 | Accounts and manual transactions |
| H15–H20 | Statement ingestion MVP |
| H20–H25 | Budgets and goals |
| H25–H29 | Investment research MVP |
| H29–H34 | Advisor proof of concept |
| H34–H37 | Audit and execution logging completion |
| H37–H40 | Integration tests and demo deployment |

Parallel work can change calendar elapsed time, but the total estimated effort remains 40 team-hours. Re-plan when a dependency or acceptance criterion is not met.

## 15. Definition of Done

A story can be moved to **Done** only when:

- [ ] All acceptance criteria are met.
- [ ] Required permission and ownership checks are implemented.
- [ ] Relevant success, validation and failure tests pass.
- [ ] Sensitive information is not exposed in API responses or logs.
- [ ] Database changes have migrations and are reviewed.
- [ ] Important state changes generate the required audit events.
- [ ] API or user-facing behavior is documented.
- [ ] Changes are reviewed and merged into the agreed integration branch.

## 16. Related project documentation

- [System Architecture](./architecture.md)
- [Documentation index](./README.md)
