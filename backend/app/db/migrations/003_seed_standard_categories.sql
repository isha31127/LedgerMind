-- LM-25: default (system) categories shared by all users.
-- debit = expense, credit = income, both = either.

INSERT INTO transaction_categories (user_id, name, transaction_type, is_system)
SELECT NULL, v.name, v.transaction_type, TRUE
FROM (
    VALUES
        ('Salary', 'credit'),
        ('Business Income', 'credit'),
        ('Interest and Dividends', 'credit'),
        ('Other Income', 'credit'),
        ('Food and Dining', 'debit'),
        ('Groceries', 'debit'),
        ('Rent', 'debit'),
        ('Utilities', 'debit'),
        ('Transport', 'debit'),
        ('Healthcare', 'debit'),
        ('Education', 'debit'),
        ('Shopping', 'debit'),
        ('Entertainment', 'debit'),
        ('Other Expense', 'debit'),
        ('Transfer', 'both')
) AS v(name, transaction_type)
WHERE NOT EXISTS (
    SELECT 1
    FROM transaction_categories AS c
    WHERE c.is_system = TRUE
      AND c.user_id IS NULL
      AND LOWER(c.name) = LOWER(v.name)
);