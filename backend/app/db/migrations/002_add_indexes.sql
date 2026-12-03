
-- =========================================================
-- LedgerMind - Migration 002
-- Add indexes for foreign keys and common lookups
-- =========================================================

-- Core and Expense Analysis

CREATE INDEX idx_accounts_user_id
    ON accounts(user_id);

CREATE INDEX idx_statement_uploads_user_id
    ON statement_uploads(user_id);

CREATE INDEX idx_statement_uploads_account_id
    ON statement_uploads(account_id);

CREATE INDEX idx_transaction_categories_user_id
    ON transaction_categories(user_id);

CREATE INDEX idx_transactions_user_id
    ON transactions(user_id);

CREATE INDEX idx_transactions_account_id
    ON transactions(account_id);

CREATE INDEX idx_transactions_statement_id
    ON transactions(statement_id);

CREATE INDEX idx_transactions_category_id
    ON transactions(category_id);

CREATE INDEX idx_transactions_transaction_date
    ON transactions(transaction_date);

CREATE INDEX idx_recurring_transactions_user_id
    ON recurring_transactions(user_id);

CREATE INDEX idx_recurring_transactions_account_id
    ON recurring_transactions(account_id);

CREATE INDEX idx_recurring_transactions_category_id
    ON recurring_transactions(category_id);

-- Budget Planning

CREATE INDEX idx_budgets_user_id
    ON budgets(user_id);

CREATE INDEX idx_budgets_category_id
    ON budgets(category_id);

-- Financial Goals

CREATE INDEX idx_financial_goals_user_id
    ON financial_goals(user_id);

CREATE INDEX idx_goal_contributions_goal_id
    ON goal_contributions(goal_id);

-- Investment Research

CREATE INDEX idx_investment_research_notes_user_id
    ON investment_research_notes(user_id);

-- Autonomous Financial Advisor

CREATE INDEX idx_advisor_sessions_user_id
    ON advisor_sessions(user_id);

CREATE INDEX idx_advisor_messages_session_id
    ON advisor_messages(session_id);

CREATE INDEX idx_advisor_insights_user_id
    ON advisor_insights(user_id);

-- Observability

CREATE INDEX idx_audit_logs_actor_user_id
    ON audit_logs(actor_user_id);

CREATE INDEX idx_audit_logs_request_id
    ON audit_logs(request_id);

CREATE INDEX idx_audit_logs_trace_id
    ON audit_logs(trace_id);

CREATE INDEX idx_authentication_events_user_id
    ON authentication_events(user_id);

CREATE INDEX idx_authentication_events_request_id
    ON authentication_events(request_id);

CREATE INDEX idx_agent_execution_logs_user_id
    ON agent_execution_logs(user_id);

CREATE INDEX idx_agent_execution_logs_parent_execution_id
    ON agent_execution_logs(parent_execution_id);

CREATE INDEX idx_agent_execution_logs_trace_id
    ON agent_execution_logs(trace_id);

CREATE INDEX idx_statement_processing_logs_statement_upload_id
    ON statement_processing_logs(statement_upload_id);

CREATE INDEX idx_application_logs_user_id
    ON application_logs(user_id);

CREATE INDEX idx_application_logs_request_id
    ON application_logs(request_id);

CREATE INDEX idx_application_logs_trace_id
    ON application_logs(trace_id);

-- RBAC

CREATE INDEX idx_user_roles_role_id
    ON user_roles(role_id);

CREATE INDEX idx_role_permissions_permission_id
    ON role_permissions(permission_id);
