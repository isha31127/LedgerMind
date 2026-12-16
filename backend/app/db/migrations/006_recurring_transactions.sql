-- LM-28: Extend recurring transaction management fields.

ALTER TABLE recurring_transactions
    ADD COLUMN IF NOT EXISTS start_date DATE,
    ADD COLUMN IF NOT EXISTS end_date DATE,
    ADD COLUMN IF NOT EXISTS status VARCHAR(20) NOT NULL DEFAULT 'active';

-- Preserve existing records when backfilling the required start date.
UPDATE recurring_transactions
SET start_date = COALESCE(
    next_expected_date,
    created_at::DATE,
    CURRENT_DATE
)
WHERE start_date IS NULL;

ALTER TABLE recurring_transactions
    ALTER COLUMN start_date SET NOT NULL;

ALTER TABLE recurring_transactions
    ADD CONSTRAINT recurring_transactions_status_check
    CHECK (status IN ('active', 'paused', 'completed'));

ALTER TABLE recurring_transactions
    ADD CONSTRAINT recurring_transactions_date_range_check
    CHECK (end_date IS NULL OR end_date >= start_date);