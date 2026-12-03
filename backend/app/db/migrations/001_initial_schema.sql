-- LedgerMind - Initial Schema Migration
-- Migration: 001_initial_schema
-- Section 1: Core and Expense Analysis

-- 1. Users
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. Financial Profiles
CREATE TABLE financial_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID UNIQUE REFERENCES users(id),
    monthly_income NUMERIC(15, 2) DEFAULT 0,
    risk_profile VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. Accounts
CREATE TABLE accounts (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    name VARCHAR(100) NOT NULL,
    account_type VARCHAR(30),
    balance NUMERIC(15, 2) DEFAULT 0,
    currency CHAR(3) DEFAULT 'INR',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 4. Statement Uploads
CREATE TABLE statement_uploads (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    account_id UUID REFERENCES accounts(id),
    file_name VARCHAR(255) NOT NULL,
    file_type VARCHAR(10),
    file_path TEXT NOT NULL,
    upload_status VARCHAR(20),
    total_transactions INTEGER DEFAULT 0,
    uploaded_at TIMESTAMPTZ DEFAULT NOW()
);

-- 5. Transaction Categories
CREATE TABLE transaction_categories (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    name VARCHAR(60) NOT NULL,
    transaction_type VARCHAR(10),
    is_system BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 6. Transactions
CREATE TABLE transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    account_id UUID REFERENCES accounts(id),
    statement_id UUID REFERENCES statement_uploads(id),
    category_id UUID REFERENCES transaction_categories(id),
    amount NUMERIC(15, 2) NOT NULL CHECK (amount > 0),
    transaction_type VARCHAR(10),
    merchant VARCHAR(255),
    description TEXT,
    transaction_date TIMESTAMPTZ NOT NULL,
    source VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 7. Recurring Transactions
CREATE TABLE recurring_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    account_id UUID REFERENCES accounts(id),
    category_id UUID REFERENCES transaction_categories(id),
    merchant VARCHAR(255),
    amount NUMERIC(15, 2) NOT NULL,
    frequency VARCHAR(20),
    next_expected_date DATE,
    detection_method VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================================
-- Section 2: Budget Planning
-- =========================================================

CREATE TABLE budgets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    category_id UUID REFERENCES transaction_categories(id),
    limit_amount NUMERIC(15, 2) NOT NULL,
    period VARCHAR(20),
    start_date DATE NOT NULL,
    end_date DATE,
    alert_threshold NUMERIC(5, 2) DEFAULT 80,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================================
-- Section 3: Financial Goals
-- =========================================================

CREATE TABLE financial_goals (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    title VARCHAR(150) NOT NULL,
    description TEXT,
    target_amount NUMERIC(15, 2) NOT NULL,
    current_amount NUMERIC(15, 2) DEFAULT 0,
    monthly_contribution NUMERIC(15, 2) DEFAULT 0,
    target_date DATE,
    priority SMALLINT,
    status VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE goal_contributions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    goal_id UUID REFERENCES financial_goals(id),
    amount NUMERIC(15, 2) NOT NULL,
    contribution_date TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================================
-- Section 4: Investment Research
-- =========================================================

CREATE TABLE investment_research_notes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    ticker_symbol VARCHAR(30) NOT NULL,
    asset_name VARCHAR(150),
    asset_class VARCHAR(30),
    sentiment VARCHAR(20),
    summary TEXT NOT NULL,
    research_source JSONB,
    researched_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================================
-- Section 5: Autonomous Financial Advisor
-- =========================================================

CREATE TABLE advisor_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    session_title VARCHAR(200),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE advisor_messages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID REFERENCES advisor_sessions(id),
    role VARCHAR(20),
    content TEXT NOT NULL,
    agent_name VARCHAR(100),
    tool_name VARCHAR(100),
    metadata JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE advisor_insights (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    source_module VARCHAR(30),
    insight_type VARCHAR(40),
    title VARCHAR(200) NOT NULL,
    description TEXT,
    recommendation TEXT NOT NULL,
    action_payload JSONB,
    status VARCHAR(20),
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- =========================================================
-- Section 6: Observability
-- =========================================================

-- 15. Audit Logs
CREATE TABLE audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_user_id UUID REFERENCES users(id),
    actor_type VARCHAR(30) NOT NULL,
    action VARCHAR(100) NOT NULL,
    resource_type VARCHAR(50) NOT NULL,
    resource_id UUID,
    request_id UUID,
    trace_id VARCHAR(64),
    outcome VARCHAR(20) NOT NULL,
    metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL
);

-- 16. Authentication Events
CREATE TABLE authentication_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    event_type VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL,
    ip_address INET,
    user_agent TEXT,
    failure_reason VARCHAR(255),
    request_id UUID,
    trace_id VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL
);

-- 17. Agent Execution Logs
CREATE TABLE agent_execution_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID REFERENCES users(id),
    agent_name VARCHAR(100) NOT NULL,
    execution_type VARCHAR(30) NOT NULL,
    parent_execution_id UUID REFERENCES agent_execution_logs(id),
    status VARCHAR(20) NOT NULL,
    trace_id VARCHAR(64),
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    duration_ms BIGINT,
    error_code VARCHAR(100),
    error_message TEXT,
    metadata JSONB
);

-- 18. Statement Processing Logs
CREATE TABLE statement_processing_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    statement_upload_id UUID NOT NULL REFERENCES statement_uploads(id),
    stage VARCHAR(50) NOT NULL,
    status VARCHAR(20) NOT NULL,
    total_records INTEGER DEFAULT 0,
    successful_records INTEGER DEFAULT 0,
    failed_records INTEGER DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL
);

-- 19. Application Logs
CREATE TABLE application_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    level VARCHAR(20) NOT NULL,
    service_name VARCHAR(100) NOT NULL,
    logger_name VARCHAR(150),
    message TEXT NOT NULL,
    request_id UUID,
    trace_id VARCHAR(64),
    span_id VARCHAR(32),
    user_id UUID REFERENCES users(id),
    endpoint VARCHAR(255),
    http_method VARCHAR(10),
    status_code INTEGER,
    exception_type VARCHAR(150),
    metadata JSONB,
    created_at TIMESTAMPTZ NOT NULL
);

-- =========================================================
-- Section 7: Role-Based Access Control (RBAC)
-- =========================================================

-- 20. Roles
CREATE TABLE roles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(50) UNIQUE NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 21. Permissions
CREATE TABLE permissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) UNIQUE NOT NULL,
    resource VARCHAR(50) NOT NULL,
    action VARCHAR(50) NOT NULL,
    description TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 22. User Roles
CREATE TABLE user_roles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES users(id),
    role_id UUID NOT NULL REFERENCES roles(id),
    assigned_at TIMESTAMPTZ DEFAULT NOW(),

    CONSTRAINT uq_user_roles UNIQUE (user_id, role_id)
);

-- 23. Role Permissions
CREATE TABLE role_permissions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    role_id UUID NOT NULL REFERENCES roles(id),
    permission_id UUID NOT NULL REFERENCES permissions(id),
    created_at TIMESTAMPTZ DEFAULT NOW(),

    CONSTRAINT uq_role_permissions UNIQUE (role_id, permission_id)
);
