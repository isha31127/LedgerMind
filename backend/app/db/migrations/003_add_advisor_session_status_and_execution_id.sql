ALTER TABLE advisor_sessions
ADD COLUMN status VARCHAR(20) NOT NULL DEFAULT 'active';

ALTER TABLE advisor_sessions
ADD CONSTRAINT chk_advisor_sessions_status
CHECK (status IN ('active', 'archived', 'closed'));

ALTER TABLE advisor_messages
ADD COLUMN execution_id UUID;

ALTER TABLE advisor_messages
ADD CONSTRAINT fk_advisor_messages_execution
FOREIGN KEY (execution_id)
REFERENCES agent_execution_logs(id)
ON DELETE SET NULL;

CREATE INDEX idx_advisor_messages_execution_id
ON advisor_messages(execution_id);