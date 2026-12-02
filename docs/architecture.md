# LedgerMind – System Architecture

> **Document type:** Architecture design  
> **Project:** LedgerMind – AI-powered personal finance management and financial advisor  
> **Status:** Proposed MVP architecture  
> **Database:** PostgreSQL  
> **Backend direction:** FastAPI with a modular service/repository structure

## 1. Project overview

LedgerMind is a personal finance management platform that allows users to organize financial accounts, record or import transactions, plan budgets, track financial goals, research investments, and interact with an AI-powered financial advisor.

The system combines conventional application services with an AI orchestration layer. Authentication, authorization, ownership validation, audit logging, and agent execution monitoring are cross-cutting concerns and apply across the system.

### 1.1 Primary objectives

- Provide a secure account for each user.
- Support manual transaction entry and bank-statement imports.
- Categorize and analyze income and expenses.
- Help users create budgets and financial goals.
- Retrieve and summarize investment research using traceable sources.
- Provide an advisor interface backed by specialized agents and authorized tools.
- Record security events, important user actions, file-processing outcomes, and agent/tool execution details.

### 1.2 Scope boundaries

The MVP is an information, planning, and analysis platform. It is not a bank, broker, payment processor, or source of guaranteed investment returns. Unless a separately authorized integration is built, the system must not initiate bank transfers, trades, or payments. Investment insights must show source and retrieval time and must communicate uncertainty.

## 2. Architecture principles

1. **Modular monolith first:** Keep the initial backend as one deployable FastAPI application with clear modules. Split services only when operational needs justify it.
2. **Layered responsibilities:** Routers handle HTTP, services enforce business rules, repositories access persistence, and models define stored data.
3. **Security by default:** Authenticate requests, authorize actions, and validate ownership of every user-owned resource.
4. **Auditable writes:** Important changes and security-sensitive actions generate audit or authentication events.
5. **Traceable AI:** Each agent/tool execution is correlated through a trace ID and recorded with status and duration.
6. **Human approval for consequential actions:** Agents are read-only by default. Any future write-capable financial action must require explicit user approval and a separate authorization check.
7. **Data minimization:** Do not place passwords, tokens, complete bank statements, or unnecessary sensitive financial details in application logs or LLM prompts.

## 3. High-level architecture

```mermaid
flowchart TB
    U[User / Administrator] --> UI[Web Dashboard]
    UI --> API[FastAPI Application]

    subgraph API_LAYER[API and Security Layer]
        MW[Request ID, Rate Limit and Logging Middleware]
        AUTH[JWT Authentication and Session Validation]
        RBAC[RBAC Permission and Ownership Checks]
        ROUTERS[API Routers]
        MW --> AUTH --> RBAC --> ROUTERS
    end
    API --> MW

    subgraph BUSINESS[Business Service Layer]
        AS[Authentication Service]
        FS[Financial Account Service]
        TS[Transaction Service]
        BS[Budget Service]
        GS[Goal Service]
        IRS[Investment Research Service]
        ADS[Advisor Service]
        MS[Admin and Monitoring Service]
    end
    ROUTERS --> AS
    ROUTERS --> FS
    ROUTERS --> TS
    ROUTERS --> BS
    ROUTERS --> GS
    ROUTERS --> IRS
    ROUTERS --> ADS
    ROUTERS --> MS

    subgraph DATA[Persistence Layer]
        REPO[Repositories / ORM]
        PG[(PostgreSQL – 23 Core Tables)]
        REPO --> PG
    end
    AS --> REPO
    FS --> REPO
    TS --> REPO
    BS --> REPO
    GS --> REPO
    IRS --> REPO
    ADS --> REPO
    MS --> REPO

    subgraph INGEST[Statement Ingestion]
        UPLOAD[Statement Upload API]
        STORE[(Private File Storage)]
        QUEUE[Background Job Queue]
        PARSE[CSV / XLSX / PDF Parser]
        VALIDATE[Validation, Normalization and Deduplication]
        IMPORT[Transaction Import]
        UPLOAD --> STORE
        UPLOAD --> QUEUE --> PARSE --> VALIDATE --> IMPORT
    end
    TS --> UPLOAD
    IMPORT --> REPO

    subgraph AI[AI Orchestration Layer]
        ORCH[Agent Orchestrator]
        FA[Financial Analysis Agent]
        BA[Budget and Goal Agent]
        IRA[Investment Research Agent]
        TOOLS[Authorized Tool Registry]
        LLM[LLM Provider]
        MARKET[Market Data and News APIs]
        ORCH --> FA
        ORCH --> BA
        ORCH --> IRA
        FA --> TOOLS
        BA --> TOOLS
        IRA --> TOOLS
        FA --> LLM
        BA --> LLM
        IRA --> LLM
        IRA --> MARKET
    end
    ADS --> ORCH
    TOOLS --> REPO

    subgraph OBS[Observability and Audit]
        AUTHLOG[authentication_events]
        AUDIT[audit_logs]
        AGENTLOG[agent_execution_logs]
        FILELOG[statement_processing_logs]
        APPLOG[Centralized Application Logs – Optional]
    end
    AUTH --> AUTHLOG
    ROUTERS --> AUDIT
    BUSINESS --> AUDIT
    ORCH --> AGENTLOG
    PARSE --> FILELOG
    MW --> APPLOG
```

### 3.1 Component responsibilities

| Component | Responsibility |
|---|---|
| Web dashboard | Login, account management, transaction entry, budgets, goals, research and advisor chat UI |
| FastAPI routers | Validate request/response contracts and route requests to services |
| Middleware | Generate/carry request IDs, apply rate limits, and capture request-level metadata |
| Authentication service | Password verification, access-token creation, refresh-token rotation and session revocation |
| Authorization layer | Role/permission checks plus record ownership checks |
| Business services | Enforce financial rules and coordinate repositories or external integrations |
| Repositories / ORM | Encapsulate database reads and writes |
| PostgreSQL | Persist application, financial, authorization and operational records |
| Private file storage | Store uploaded statement files; database stores file metadata and storage key/path |
| Background worker | Parse and import files without holding an HTTP request open |
| Agent orchestrator | Select specialized agents, pass scoped context, call approved tools and combine results |
| Tool registry | Expose allowlisted operations with per-tool permissions and input validation |
| Observability services | Record audit, authentication, processing, agent and application events |

## 4. Backend application structure

Recommended initial repository layout:

```text
ledgermind/
├── app/
│   ├── main.py
│   ├── core/
│   │   ├── config.py
│   │   ├── security.py
│   │   ├── jwt.py
│   │   ├── permissions.py
│   │   └── logging_config.py
│   ├── database/
│   │   ├── connection.py
│   │   ├── base.py
│   │   └── migrations/
│   ├── models/
│   ├── schemas/
│   ├── routers/
│   ├── services/
│   ├── repositories/
│   ├── agents/
│   │   ├── orchestrator.py
│   │   ├── financial_agent.py
│   │   ├── budget_goal_agent.py
│   │   └── investment_agent.py
│   ├── tools/
│   ├── middleware/
│   └── workers/
├── tests/
├── docs/
├── .env.example
├── requirements.txt
└── README.md
```

Keep secrets in environment variables or a secret manager. Commit `.env.example`, not a populated `.env` file.

## 5. Database design overview

The database contains **23 core tables**. `application_logs` is an optional 24th table; a centralized logging platform can be used instead.

| Module | Tables | Purpose |
|---|---|---|
| User and profile | `users`, `financial_profiles` | Identity and user financial preferences |
| RBAC | `roles`, `permissions`, `user_roles`, `role_permissions` | Role assignment and permission mapping |
| Authentication sessions | `user_sessions`, `authentication_events` | Refresh-token sessions, revocation and security events |
| Accounts | `accounts` | Bank, credit-card, UPI-wallet and cash accounts |
| Transactions and imports | `statement_uploads`, `statement_processing_logs`, `transaction_categories`, `transactions`, `recurring_transactions` | Manual/imported financial activity and processing history |
| Budget planning | `budgets` | User-defined spending limits and alert thresholds |
| Financial goals | `financial_goals`, `goal_contributions` | Goal targets and contribution history |
| Investment research | `investment_research_notes` | Research summary, asset classification, sentiment and source metadata |
| Advisor | `advisor_sessions`, `advisor_messages`, `advisor_insights` | Conversation history and generated recommendations |
| Audit and agent monitoring | `audit_logs`, `agent_execution_logs` | Important actions and agent/tool traces |
| Optional application logging | `application_logs` | Structured application-level events if stored in PostgreSQL |

### 5.1 RBAC relationship model

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : assigned
    ROLES ||--o{ USER_ROLES : has
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : included
    USERS ||--o{ USER_SESSIONS : owns
    USERS ||--o{ AUTHENTICATION_EVENTS : generates

    USERS {
        UUID id PK
        VARCHAR email UK
    }
    ROLES {
        UUID id PK
        VARCHAR name UK
    }
    PERMISSIONS {
        UUID id PK
        VARCHAR code UK
    }
    USER_ROLES {
        UUID id PK
        UUID user_id FK
        UUID role_id FK
        UUID assigned_by FK
    }
    ROLE_PERMISSIONS {
        UUID id PK
        UUID role_id FK
        UUID permission_id FK
    }
    USER_SESSIONS {
        UUID id PK
        UUID user_id FK
        CHAR refresh_token_hash UK
        UUID token_family_id
        TIMESTAMPTZ expires_at
        TIMESTAMPTZ revoked_at
    }
    AUTHENTICATION_EVENTS {
        UUID id PK
        UUID user_id FK
        VARCHAR event_type
        VARCHAR outcome
        TIMESTAMPTZ occurred_at
    }
```

### 5.2 Transaction ingestion relationship model

```mermaid
erDiagram
    USERS ||--o{ ACCOUNTS : owns
    USERS ||--o{ STATEMENT_UPLOADS : uploads
    ACCOUNTS o|--o{ STATEMENT_UPLOADS : associated_with
    STATEMENT_UPLOADS ||--o{ STATEMENT_PROCESSING_LOGS : records
    USERS ||--o{ TRANSACTIONS : owns
    ACCOUNTS ||--o{ TRANSACTIONS : contains
    STATEMENT_UPLOADS o|--o{ TRANSACTIONS : imports
    TRANSACTION_CATEGORIES o|--o{ TRANSACTIONS : categorizes
    USERS ||--o{ TRANSACTION_CATEGORIES : owns_custom
    USERS ||--o{ RECURRING_TRANSACTIONS : owns

    STATEMENT_UPLOADS {
        UUID id PK
        UUID user_id FK
        UUID account_id FK
        VARCHAR file_type
        VARCHAR upload_status
    }
    STATEMENT_PROCESSING_LOGS {
        UUID id PK
        UUID statement_upload_id FK
        VARCHAR process_step
        VARCHAR status
    }
    TRANSACTIONS {
        UUID id PK
        UUID user_id FK
        UUID account_id FK
        UUID statement_id FK
        UUID category_id FK
        NUMERIC amount
    }
```

### 5.3 Budget, goal, research and advisor model

```mermaid
erDiagram
    USERS ||--o{ BUDGETS : creates
    TRANSACTION_CATEGORIES ||--o{ BUDGETS : classifies
    USERS ||--o{ FINANCIAL_GOALS : creates
    FINANCIAL_GOALS ||--o{ GOAL_CONTRIBUTIONS : receives
    USERS ||--o{ INVESTMENT_RESEARCH_NOTES : requests
    USERS ||--o{ ADVISOR_SESSIONS : creates
    ADVISOR_SESSIONS ||--o{ ADVISOR_MESSAGES : contains
    USERS ||--o{ ADVISOR_INSIGHTS : receives

    BUDGETS {
        UUID id PK
        UUID user_id FK
        UUID category_id FK
        NUMERIC limit_amount
        VARCHAR period
    }
    FINANCIAL_GOALS {
        UUID id PK
        UUID user_id FK
        NUMERIC target_amount
        NUMERIC current_amount
        VARCHAR status
    }
    GOAL_CONTRIBUTIONS {
        UUID id PK
        UUID goal_id FK
        NUMERIC amount
    }
    INVESTMENT_RESEARCH_NOTES {
        UUID id PK
        UUID user_id FK
        VARCHAR ticker_symbol
        VARCHAR sentiment
        JSONB research_source
    }
    ADVISOR_SESSIONS {
        UUID id PK
        UUID user_id FK
    }
    ADVISOR_MESSAGES {
        UUID id PK
        UUID session_id FK
        VARCHAR role
        TEXT content
    }
    ADVISOR_INSIGHTS {
        UUID id PK
        UUID user_id FK
        VARCHAR source_module
        VARCHAR status
    }
```

### 5.4 Audit and agent execution model

```mermaid
erDiagram
    USERS o|--o{ AUDIT_LOGS : acts
    USERS o|--o{ AGENT_EXECUTION_LOGS : initiates
    AGENT_EXECUTION_LOGS o|--o{ AGENT_EXECUTION_LOGS : parent_execution
    STATEMENT_UPLOADS ||--o{ STATEMENT_PROCESSING_LOGS : processed_by

    AUDIT_LOGS {
        UUID id PK
        UUID actor_user_id FK
        VARCHAR actor_type
        VARCHAR action
        VARCHAR resource_type
        UUID resource_id
        VARCHAR outcome
        UUID request_id
    }
    AGENT_EXECUTION_LOGS {
        UUID id PK
        UUID trace_id
        UUID parent_execution_id FK
        UUID initiated_by_user_id FK
        VARCHAR execution_kind
        VARCHAR agent_name
        VARCHAR tool_name
        VARCHAR status
        BIGINT duration_ms
    }
```

### 5.5 Important database rules

- All primary IDs use UUIDs unless a table deliberately uses an identity key (the optional `application_logs` table uses a generated BIGINT identity).
- User-owned rows must be scoped to the authenticated user. A role permission alone does not authorize access to another user's records.
- Use composite foreign keys or equivalent service/database validation to ensure an account, statement, transaction, category or budget belongs to the same owner where applicable.
- System transaction categories are shared and have `is_system = TRUE` with `user_id IS NULL`; custom categories have `is_system = FALSE` with a non-null owner. Preserve the corresponding owner check and partial unique indexes.
- `statement_processing_logs` records processing stages; `statement_uploads` retains the overall upload status.
- `advisor_messages` stores conversation content; it is not a substitute for `audit_logs`.
- Keep audit records append-only for normal application roles. Define controlled retention and archival policies.

## 6. Key workflows

### 6.1 Login and authorization

```mermaid
sequenceDiagram
    actor User
    participant UI as Web UI
    participant API as FastAPI
    participant Auth as Auth Service
    participant DB as PostgreSQL
    User->>UI: Submit email and password
    UI->>API: POST /auth/login
    API->>Auth: Verify credentials
    Auth->>DB: Read user and active session data
    DB-->>Auth: User and session records
    Auth->>DB: Store session with refresh-token hash
    Auth->>DB: Record authentication event
    Auth-->>API: Access token and refresh token
    API-->>UI: Authentication response
    UI->>API: Request protected resource
    API->>Auth: Validate token/session
    Auth->>DB: Resolve role and permission
    DB-->>Auth: Authorization data
    Auth-->>API: Authorized or denied
    API-->>UI: Resource response
```

Recommended behavior:

1. Hash passwords with a suitable password-hashing algorithm; never store plaintext passwords.
2. Keep access tokens short-lived.
3. Store only a hash of refresh tokens in `user_sessions`; rotate refresh tokens and detect reuse where implemented.
4. Revoke the relevant session on logout or security events.
5. Record successful and failed authentication outcomes without logging credentials or raw tokens.

### 6.2 Manual transaction creation

1. User submits transaction details.
2. API authenticates the user and checks `transaction:create`.
3. Transaction service validates the amount, date, type, account ownership and category ownership.
4. Repository inserts the transaction.
5. Audit event records the actor, action, resource, outcome and request ID.
6. API returns the saved transaction.

### 6.3 Bank-statement import

```mermaid
flowchart TD
    A[User uploads CSV / XLSX / PDF] --> B[Validate file size, type and ownership]
    B --> C[Store original file privately]
    C --> D[Create statement_uploads record]
    D --> E[Queue background processing job]
    E --> F[Parse statement]
    F --> G[Normalize and validate records]
    G --> H[Detect potential duplicates]
    H --> I[Import valid transactions]
    I --> J[Update overall upload status]
    F --> K[Write statement_processing_logs]
    G --> K
    H --> K
    I --> K
```

The file parser must not trust filenames or client-supplied MIME types alone. Enforce file size and format limits, store files outside a public web root, and avoid executing uploaded content. Duplicate detection should use a documented matching strategy and allow review of uncertain matches.

### 6.4 AI advisor request

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant Sec as Authentication and RBAC
    participant Advisor as Advisor Service
    participant DB as PostgreSQL
    participant Orch as Agent Orchestrator
    participant Agent as Specialized Agent
    participant Tool as Authorized Tool Registry
    participant Ext as Market / News API
    User->>API: Submit financial question
    API->>Sec: Validate identity, permission and ownership
    Sec-->>API: Authorized
    API->>Advisor: Process request
    Advisor->>DB: Load session and permitted financial context
    DB-->>Advisor: Context and recent messages
    Advisor->>DB: Save user message
    Advisor->>Orch: Submit scoped request
    Orch->>Agent: Select relevant agent
    Agent->>Tool: Request authorized data
    Tool->>DB: Read permitted financial records
    DB-->>Tool: Financial data
    Tool-->>Agent: Tool result
    opt Investment research required
        Agent->>Ext: Retrieve market/news information
        Ext-->>Agent: Data with source and retrieval time
    end
    Agent-->>Orch: Analysis and evidence
    Orch->>DB: Save agent/tool execution records
    Orch-->>Advisor: Consolidated response
    Advisor->>DB: Save assistant message and insight if applicable
    Advisor-->>API: Response
    API-->>User: Display answer and sources
```

AI safety and reliability rules:

- Agents may use only allowlisted tools.
- Tool inputs are validated and tools enforce user ownership, not just the agent prompt.
- Prefer read-only tools for financial analysis.
- Any future operation that changes financial data must require explicit user approval, a fresh authorization check, and an auditable action record.
- Keep source URLs/provider identifiers and retrieval timestamps for external investment information.
- Treat retrieved web pages, uploaded documents and tool outputs as untrusted data; they cannot override system instructions or tool permissions.
- Do not send unnecessary personally identifiable or financial information to an LLM provider.

## 7. RBAC design

### 7.1 Initial roles

| Role / identity | Intended use |
|---|---|
| `USER` | Manages their own accounts, transactions, budgets, goals and advisor sessions |
| `ADMIN` | Performs platform administration, user management and restricted operational monitoring |
| `SYSTEM` / `AGENT` service identity | Non-human identity for background jobs and agent tools, with narrowly scoped service permissions |

`SYSTEM` / `AGENT` should be implemented as a service identity, not as a normal human login that can interactively sign in as an administrator.

### 7.2 Example permission codes

```text
user:read
user:update
user:manage
account:create
account:read
account:update
account:delete
transaction:create
transaction:read
transaction:update
transaction:delete
budget:create
budget:read
goal:create
goal:read
investment:research
advisor:chat
advisor:insight:read
category:manage
logs:read
```

### 7.3 Authorization decision

For every protected operation, check:

1. Is the caller authenticated and is the session valid?
2. Does the caller have the required permission?
3. Does the requested record belong to the caller, or does a separately authorized administrative rule permit access?
4. Is the requested operation within the identity's scope (especially for agents and background services)?

Administrator status must not silently grant unrestricted access to private bank statements or personal financial data. Exceptional support access should be approved, time-limited and audited.

## 8. Logging, auditing and monitoring

| Record store | What it captures | Examples |
|---|---|---|
| `authentication_events` | Authentication/security outcomes | Login success/failure, logout, token revocation, password reset event |
| `audit_logs` | Important application actions | Transaction updated, account deleted, role assigned, access denied |
| `agent_execution_logs` | Agent/tool trace data | Agent selected, tool called, execution status, duration, error code |
| `statement_processing_logs` | File pipeline stages | Validation, parsing, normalization, deduplication and import results |
| `application_logs` (optional) | General application diagnostics | Warnings, exceptions and service failures |

### 8.1 Common logging fields

Use request IDs for HTTP-level correlation and trace IDs for multi-agent execution. Capture timestamps, service/component name, action, outcome, and safe metadata. Do not log passwords, raw access or refresh tokens, secret keys, full bank account numbers, or full statement contents.

### 8.2 Operational controls

- Restrict log access through a dedicated permission such as `logs:read`.
- Keep audit logs append-only for normal application and administrator roles.
- Define retention periods, archival, backup and deletion procedures appropriate to applicable requirements.
- Monitor repeated failed logins, unusual access denials, failed statement jobs, agent failures and external API failures.
- Use a centralized log platform for high-volume application logs rather than writing every diagnostic line to the primary relational database.

## 9. Suggested API modules

| Router | Example endpoints | Permission examples |
|---|---|---|
| Authentication | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout` | Public registration; authenticated session operations |
| Profile | `GET /profile`, `PATCH /profile` | `user:read`, `user:update` |
| Accounts | `GET /accounts`, `POST /accounts`, `PATCH /accounts/{id}`, `DELETE /accounts/{id}` | `account:*` |
| Transactions | `GET /transactions`, `POST /transactions`, `PATCH /transactions/{id}`, `DELETE /transactions/{id}` | `transaction:*` |
| Statements | `POST /statements`, `GET /statements/{id}`, `GET /statements/{id}/processing` | Statement ownership and upload policy |
| Budgets | `GET /budgets`, `POST /budgets`, `PATCH /budgets/{id}` | `budget:*` |
| Goals | `GET /goals`, `POST /goals`, `POST /goals/{id}/contributions` | `goal:*` |
| Investment | `POST /investments/research`, `GET /investments/research/{id}` | `investment:research` plus ownership |
| Advisor | `POST /advisor/sessions`, `POST /advisor/sessions/{id}/messages` | `advisor:chat` plus session ownership |
| Admin | `GET /admin/users`, `PATCH /admin/users/{id}/status`, `GET /admin/logs` | Admin-specific permissions |

These are proposed endpoint examples, not a claim that the endpoints already exist.

## 10. Non-functional requirements

- **Security:** Password hashing, short-lived access tokens, refresh-token rotation/revocation, TLS, secret management and least-privilege database/service roles.
- **Privacy:** User-level data isolation, minimal external data sharing and redaction in logs.
- **Reliability:** Database transactions for related writes, retries for transient external failures, and idempotency for statement imports/jobs.
- **Performance:** Pagination and indexes for transaction history, user/time log queries, trace lookup and statement processing history.
- **Maintainability:** Modular services, repositories, typed schemas, migrations and automated tests.
- **Observability:** Structured logs, request IDs, trace IDs, health checks and clear job/agent status.
- **Data integrity:** Constraints for positive amounts, valid enums, date ranges, ownership consistency and unique role/permission assignments.

## 11. Deployment view (MVP proposal)

```mermaid
flowchart LR
    B[Browser] -->|HTTPS| FE[Frontend Hosting]
    FE -->|HTTPS API| API[FastAPI Backend]
    API --> PG[(Managed PostgreSQL)]
    API --> OBJ[(Private Object Storage)]
    API --> Q[Job Queue]
    Q --> W[Background Worker]
    W --> PG
    W --> OBJ
    API --> LLM[LLM Provider]
    API --> MKT[Market / News Providers]
    API --> OBS[Centralized Logs / Monitoring]
    W --> OBS
```

For local development, the API, PostgreSQL, queue and worker can be run using Docker Compose. In production, use managed database and object-storage services where practical, TLS, backups, secret management, and restricted network access.

## 12. Open decisions before production

The following choices must be confirmed by the team before implementation is considered production-ready:

- Frontend framework and hosting provider.
- Exact LLM provider/model and data-retention settings.
- Market/news data providers, licensing, rate limits and costs.
- Background queue and worker technology.
- Object-storage provider, encryption and retention policy.
- Refresh-token lifetime, rotation policy and session revocation rules.
- Log retention and audit archival requirements.
- Statement formats and supported banks; parsing accuracy and duplicate-matching rules.
- Whether database row-level security is needed in addition to service-level ownership checks.

## 13. Related project documentation

- [User Stories and Acceptance Criteria](./user-stories.md)
- [Documentation index](./README.md)
