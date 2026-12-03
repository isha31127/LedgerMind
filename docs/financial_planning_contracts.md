# Financial Planning Business Rules and API Contracts

**Status:** Draft — ready for team review  
**Modules:** Budgets, Financial Goals, Recurring Transactions  
**API Prefix:** `/api/v1`

---

## 1. Purpose

This document defines the business rules, validations, calculations, and API contracts for LedgerMind's financial planning modules.

It covers:

- Budget creation, tracking, utilization, and alerts.
- Financial goal creation, progress tracking, and contributions.
- Recurring transaction creation, updates, and scheduling.

All rules are designed around the existing database schema.

## 2. Common Business Rules

### 2.1 Authentication and ownership

- Every operation must use the authenticated user's ID.
- The client must never provide or override the `user_id` used for ownership.
- Users can access only their own budgets, goals, contributions, and recurring transactions.
- Return `404 Not Found` for resources that do not exist or belong to another user, avoiding disclosure of another user's data.

### 2.2 Currency

**LedgerMind MVP supports INR only.**

- All monetary values are interpreted as Indian Rupees (INR).
- No currency conversion is performed.
- No foreign-currency aggregation is supported.
- The account currency field must be consistent with INR for transactions included in financial planning calculations.
- Non-INR accounts must not silently contribute to budget calculations.

The existing database has an account-level currency field, but budgets and transactions do not have their own currency fields. INR-only support is therefore an application-level rule.

### 2.3 Monetary precision

- Use Python `Decimal` for monetary calculations.
- Database monetary fields use `NUMERIC(15,2)`.
- Reject values with more than two decimal places unless a rounding policy is explicitly adopted.
- Never use floating-point arithmetic for financial calculations.

---

# 3. Budget Business Rules

## 3.1 Budget creation

A budget represents the maximum planned spending for a particular transaction category during a defined period.

Required fields:

- `category_id`
- `limit_amount`
- `period`
- `start_date`

Optional field:

- `end_date`
- `alert_threshold`

Rules:

1. `limit_amount` must be greater than zero.
2. `category_id` is mandatory.
3. The category must exist and be accessible to the authenticated user.
4. A category is accessible if:
   - It is a system category (`user_id IS NULL`, `is_system = TRUE`), or
   - It is a custom category belonging to the authenticated user.
5. The category's `transaction_type` must be `debit` or `both`.
6. A credit-only category cannot be used for a budget.
7. `period` must be `weekly`, `monthly`, or `yearly`.
8. `end_date`, when supplied, must not be earlier than `start_date`.
9. `alert_threshold` must be between 0 and 100.
10. Default alert threshold is 80%.

### 3.2 Budget period calculation

Calendar-based periods are used.

| Period | Start | End |
|---|---|---|
| Weekly | Monday | Sunday |
| Monthly | First day of month | Last day of month |
| Yearly | January 1 | December 31 |

The active budget window is the intersection of the calendar period and the budget's configured dates.

Both boundaries are inclusive.

For timestamp-based transaction filtering, convert the date boundaries into UTC timestamps using an exclusive upper boundary for the next day. This avoids missing transactions at the end of a day.

**Timezone policy:** UTC is used for MVP calculations because the current `users` table does not contain a timezone field. User-specific timezone support can be introduced later.

### 3.3 Spending calculation

Budget spending is calculated from the `transactions` table.

Only eligible debit transactions are included.

A transaction is eligible when:

- Its `user_id` belongs to the authenticated user.
- Its `category_id` matches the budget category.
- Its `transaction_type` is `debit`.
- Its transaction date falls within the active budget period.
- Its account belongs to the same user.
- Its account currency is INR.

Formula:

`total_spent = SUM(eligible debit transaction amounts)`

Credit transactions are excluded.

The category's `transaction_type` defines whether the category supports debit, credit, or both. The actual transaction's `transaction_type` determines whether that transaction contributes to spending.

**Important limitation:** The current `transactions` schema has no transfer classification, reversal flag, or transaction status. If transfers are stored as ordinary debit transactions, they may be counted as spending. The team must confirm how transfers are represented or introduce an explicit classification mechanism.

### 3.4 Budget utilization

Formula:

`utilization_percentage = (total_spent / limit_amount) × 100`

Remaining amount:

`remaining_amount = limit_amount - total_spent`

Rules:

- Utilization can exceed 100%.
- Remaining amount can be negative.
- Display progress indicators may be capped at 100%, but the actual utilization value must not be capped.
- Spending equal to the budget limit means the budget is fully utilized.
- Spending greater than the limit means the budget is exceeded.

### 3.5 Budget alerts

The default alert threshold is 80%.

Rules:

- An alert condition is reached when utilization is greater than or equal to the configured threshold.
- A budget-exceeded condition occurs when spending is greater than the limit.
- Notifications should be generated when a threshold is crossed, not repeatedly for every subsequent transaction.
- Notification deduplication requires application-level tracking because the current schema has no alert history table.

### 3.6 Budget update and deletion

- Users can update the limit, period, dates, category, and alert threshold.
- The updated category must pass the same category ownership and transaction-type validation as creation.
- Historical transactions must never be modified as a side effect of budget updates.
- Deleting a budget must not delete transactions.

---

# 4. Financial Goal Business Rules

## 4.1 Goal creation

Required fields:

- `title`
- `target_amount`

Optional fields:

- `description`
- `monthly_contribution`
- `target_date`
- `priority`

Rules:

1. `title` must not be empty.
2. `target_amount` must be greater than zero.
3. `monthly_contribution` must be greater than or equal to zero.
4. `priority` must be 1, 2, or 3.
5. `target_date` may be null.
6. `current_amount` is initialized to zero by the backend.
7. `status` defaults to `active`.
8. The client cannot directly set `current_amount`.

### 4.2 Goal progress calculation

Formula:

`progress_percentage = (current_amount / target_amount) × 100`

Remaining amount:

`remaining_amount = MAX(0, target_amount - current_amount)`

Rules:

- Displayed progress is capped at 100%.
- Actual `current_amount` must be preserved.
- A goal becomes completed when `current_amount >= target_amount`.

### 4.3 Goal contributions

A contribution represents money added towards a financial goal.

Required field:

- `amount`

Rules:

1. Contribution amount must be greater than zero.
2. The goal must belong to the authenticated user.
3. Only active goals can receive contributions.
4. Contributions to paused goals are rejected with `400 Bad Request`.
5. Contributions to completed goals are rejected with `409 Conflict`.
6. Contribution creation and goal progress updates must happen atomically.

When a contribution is added:

`new_current_amount = old_current_amount + contribution_amount`

The backend must:

1. Validate the goal and its status.
2. Insert the contribution record.
3. Update the goal's `current_amount`.
4. Mark the goal as completed if the target has been reached.
5. Commit all changes together.

If any operation fails, all changes must be rolled back.

### 4.4 Goal status management

Supported statuses:

- `active`
- `paused`
- `completed`

Rules:

| Status | Behavior |
|---|---|
| Active | Contributions allowed |
| Paused | Contributions rejected; goal remains visible |
| Completed | Contributions rejected |
 
Paused goals can be reactivated.

Completed goals remain completed unless an explicitly approved administrative correction or goal-editing policy is introduced.

If a user reduces the target amount to a value less than or equal to the current amount, the backend marks the goal as completed.

### 4.5 Goal deletion

- Deleting a goal with existing contributions should be restricted.
- Return `409 Conflict` when contributions exist.
- This preserves financial history.
- The current database design does not specify an `ON DELETE` action for `goal_contributions`; the database constraint and service behavior must be aligned.

---

# 5. Recurring Transaction Business Rules

## 5.1 Recurring transaction creation

Required fields:

- `amount`
- `frequency`

Optional fields:

- `account_id`
- `category_id`
- `merchant`
- `next_expected_date`

Rules:

1. Amount must be greater than zero.
2. Frequency must be one of:
   - `weekly`
   - `monthly`
   - `quarterly`
   - `yearly`
3. Account, when supplied, must belong to the authenticated user.
4. Category, when supplied, must be accessible to the authenticated user.
5. Merchant must not exceed 255 characters.
6. `next_expected_date` may be null.
7. User-created recurring transactions use `detection_method = manual`.
8. The client must not set `detection_method` directly.

### 5.2 Frequency calculation

| Frequency | Next date calculation |
|---|---|
| Weekly | Add 7 days |
| Monthly | Add 1 calendar month |
| Quarterly | Add 3 calendar months |
| Yearly | Add 1 calendar year |

When the target month does not contain the original day, use the last valid day of that month.

Examples:

- January 31 → February 28.
- January 31 → April 30 for quarterly frequency.
- February 29, 2024 → February 28, 2025 for yearly frequency.

**Scheduling limitation:** The current schema does not store an original schedule anchor. The next date is calculated from the previous `next_expected_date`. Therefore, date drift can occur. For example, January 31 → February 28 → March 28.

Preserving the original day across all future occurrences requires an additional schedule-anchor field or a separate recurrence definition.

### 5.3 Manual and AI detection

The database supports:

- `manual`
- `AI`

Rules:

- Manual recurring records are created through the user-facing API.
- AI-detected records are created by an internal detection workflow.
- AI detection should only populate `next_expected_date` when sufficient transaction history exists.
- If the next expected date cannot be inferred reliably, it remains null.
- `detection_method` represents record provenance and must not be changed through normal update APIs.

The current schema does not contain AI confidence, match count, approval status, or review history. These capabilities require additional fields or tables if needed.

### 5.4 Recurring transaction updates and deletion

- Users can update amount, frequency, merchant, account, category, and next expected date.
- Changes affect future recurrence expectations only.
- Existing historical transactions must not be modified.
- Deleting a recurring record must not delete historical transactions.

---

# 6. API Contracts

All endpoints use the `/api/v1` prefix, subject to verification against the actual router registration.

The authenticated user's ID is derived from the authentication dependency.

## 6.1 Budget APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/budgets` | Create budget |
| GET | `/budgets` | List budgets |
| GET | `/budgets/{budget_id}` | Get budget |
| PATCH | `/budgets/{budget_id}` | Update budget |
| DELETE | `/budgets/{budget_id}` | Delete budget |
| GET | `/budgets/{budget_id}/summary` | Get budget spending summary |

### Create budget request

```json
{
  "category_id": "8a1b2c3d-1111-4444-8888-123456789abc",
  "limit_amount": "10000.00",
  "period": "monthly",
  "start_date": "2026-12-01",
  "end_date": null,
  "alert_threshold": "80.00"
}
```

### Budget response

```json
{
  "id": "7a1b2c3d-1111-4444-8888-123456789abc",
  "category_id": "8a1b2c3d-1111-4444-8888-123456789abc",
  "limit_amount": "10000.00",
  "period": "monthly",
  "start_date": "2026-12-01",
  "end_date": null,
  "alert_threshold": "80.00",
  "created_at": "2026-12-01T10:00:00Z"
}
```

### Budget summary response

```json
{
  "budget_id": "7a1b2c3d-1111-4444-8888-123456789abc",
  "limit_amount": "10000.00",
  "total_spent": "6500.00",
  "remaining_amount": "3500.00",
  "utilization_percentage": "65.00",
  "alert_threshold": "80.00",
  "threshold_reached": false,
  "budget_exceeded": false,
  "period": "monthly",
  "period_start": "2026-12-01",
  "period_end": "2026-12-31",
  "currency": "INR"
}
```

Budget summary values are calculated from eligible transactions and are not stored as a separate summary table.

## 6.2 Financial Goal APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/goals` | Create goal |
| GET | `/goals` | List goals |
| GET | `/goals/{goal_id}` | Get goal |
| PATCH | `/goals/{goal_id}` | Update goal |
| DELETE | `/goals/{goal_id}` | Delete goal |
| GET | `/goals/{goal_id}/contributions` | List contributions |
| POST | `/goals/{goal_id}/contributions` | Add contribution |

### Create goal request

```json
{
  "title": "Buy a car",
  "description": "Savings for a new car",
  "target_amount": "800000.00",
  "monthly_contribution": "15000.00",
  "target_date": "2028-12-31",
  "priority": 1
}
```

### Goal response

```json
{
  "id": "9a1b2c3d-1111-4444-8888-123456789abc",
  "title": "Buy a car",
  "description": "Savings for a new car",
  "target_amount": "800000.00",
  "current_amount": "0.00",
  "monthly_contribution": "15000.00",
  "target_date": "2028-12-31",
  "priority": 1,
  "status": "active",
  "progress_percentage": "0.00",
  "remaining_amount": "800000.00",
  "created_at": "2026-12-01T10:00:00Z"
}
```

### Add contribution request

```json
{
  "amount": "10000.00"
}
```

### Contribution response

```json
{
  "id": "5a1b2c3d-1111-4444-8888-123456789abc",
  "goal_id": "9a1b2c3d-1111-4444-8888-123456789abc",
  "amount": "10000.00",
  "contribution_date": "2026-12-03T10:00:00Z",
  "created_at": "2026-12-03T10:00:00Z"
}
```

The backend sets the contribution date if the client does not provide one, according to the final schema and API implementation decision. The client cannot directly update the goal's `current_amount`.

## 6.3 Recurring Transaction APIs

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/recurring-transactions` | Create recurring transaction |
| GET | `/recurring-transactions` | List recurring transactions |
| GET | `/recurring-transactions/{recurring_id}` | Get recurring transaction |
| PATCH | `/recurring-transactions/{recurring_id}` | Update recurring transaction |
| DELETE | `/recurring-transactions/{recurring_id}` | Delete recurring transaction |

### Create recurring transaction request

```json
{
  "account_id": "2a1b2c3d-1111-4444-8888-123456789abc",
  "category_id": "3a1b2c3d-1111-4444-8888-123456789abc",
  "merchant": "Netflix",
  "amount": "649.00",
  "frequency": "monthly",
  "next_expected_date": "2027-01-03"
}
```

### Recurring transaction response

```json
{
  "id": "4a1b2c3d-1111-4444-8888-123456789abc",
  "account_id": "2a1b2c3d-1111-4444-8888-123456789abc",
  "category_id": "3a1b2c3d-1111-4444-8888-123456789abc",
  "merchant": "Netflix",
  "amount": "649.00",
  "frequency": "monthly",
  "next_expected_date": "2027-01-03",
  "detection_method": "manual",
  "created_at": "2026-12-03T10:00:00Z"
}
```

---

# 7. HTTP Status Codes and Error Responses

| Status | Meaning | Example |
|---|---|---|
| 400 | Invalid business operation | Contribution to paused goal |
| 401 | Unauthenticated | Missing or invalid token |
| 403 | Forbidden | Authenticated user lacks required permission |
| 404 | Resource not found | Budget belongs to another user |
| 409 | State conflict | Contribution to completed goal |
| 422 | Validation error | Negative amount or invalid period |
| 500 | Internal server error | Unexpected application failure |

### Example error response

```json
{
  "detail": "Cannot add contributions to a completed goal."
}
```

Use consistent error response structures across modules. Pydantic validation errors should follow the application's existing FastAPI error handling conventions.

---

