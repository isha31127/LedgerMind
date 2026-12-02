# LM-09: Financial Planning Business Rules and API Contracts

**Issue:** LM-09  
**Assignee:** Developer 3  
**Priority:** P0  
**Dependency:** LM-08  
**Status:** Proposed — pending team review and approval

---

## 1. Purpose

This document defines the business rules, calculations, validation behavior, and API contracts for the LedgerMind financial planning modules.

It covers:

1. Budget management
2. Financial goals
3. Goal contributions
4. Recurring transactions
5. API endpoints and request/response contracts
6. Validation and error handling
7. Business decisions required before implementation

The objective is to establish consistent and predictable application behavior before implementing the service and repository layers.

## 2. Database Structure

The following structures are based on the database design supplied for LM-08.

### 2.1 Budgets

| Field | Type / Constraint |
|---|---|
| id | UUID |
| user_id | UUID |
| category_id | UUID |
| limit_amount | NUMERIC(15,2), NOT NULL |
| period | weekly / monthly / yearly |
| start_date | DATE, NOT NULL |
| end_date | DATE, nullable |
| alert_threshold | NUMERIC(5,2), default 80 |
| created_at | TIMESTAMPTZ |

### 2.2 Financial Goals

| Field | Type / Constraint |
|---|---|
| id | UUID |
| user_id | UUID |
| title | VARCHAR(150), NOT NULL |
| description | Optional |
| target_amount | NUMERIC(15,2), NOT NULL |
| current_amount | NUMERIC(15,2), default 0 |
| monthly_contribution | NUMERIC(15,2), default 0 |
| target_date | DATE, nullable |
| priority | 1 / 2 / 3 |
| status | active / completed / paused |
| created_at | TIMESTAMPTZ |

### 2.3 Goal Contributions

| Field | Type / Constraint |
|---|---|
| id | UUID |
| goal_id | UUID |
| amount | NUMERIC(15,2), NOT NULL |
| contribution_date | TIMESTAMPTZ, NOT NULL |
| created_at | TIMESTAMPTZ |

### 2.4 Recurring Transactions

| Field | Type / Constraint |
|---|---|
| id | UUID |
| user_id | UUID |
| account_id | UUID, nullable |
| category_id | UUID, nullable |
| merchant | VARCHAR(255), nullable |
| amount | NUMERIC(15,2), NOT NULL |
| frequency | weekly / monthly / quarterly / yearly |
| next_expected_date | DATE, nullable |
| detection_method | AI / manual |
| created_at | TIMESTAMPTZ |

---

# 3. Budget Management Business Rules

## 3.1 Expense Calculation

A budget measures expenses associated with its category during its applicable period.

**Formula:**

Total Spending = Sum of all eligible expense transactions.

A transaction should be considered eligible when:

- It belongs to the authenticated user.
- Its transaction type is `expense`.
- Its category matches the budget category.
- Its transaction date falls within the applicable budget period.
- It has a valid status and has not been reversed or cancelled.

Income and transfers must not be included in expense calculations.

**Transaction model dependency:** The exact field names and valid statuses must be verified against the finalized transaction model before implementation.

## 3.2 Category-Specific Spending

Each budget is associated with a category through `category_id`.

Example:

| Transaction | Category | Amount |
|---|---|---:|
| Grocery purchase | Food | 1,500 |
| Restaurant | Food | 800 |
| Electricity bill | Utilities | 1,200 |
| Movie | Entertainment | 500 |

For a Food budget:

Total Food Spending = 1,500 + 800 = ₹2,300.

Transactions from other categories must not affect this budget.

Transactions without a category must not automatically be assigned to a category-specific budget.

## 3.3 Budget Periods

**Proposed calendar boundaries:**

| Period | Calculation Window |
|---|---|
| Weekly | Monday to Sunday |
| Monthly | First to last calendar day |
| Yearly | January 1 to December 31 |

The budget's `start_date` and optional `end_date` determine its active lifetime.

The effective calculation window is the intersection of:

1. The budget's active lifetime.
2. The requested reporting period.

Both dates are inclusive.

If `end_date` is NULL, the budget has no configured end date.

Example:

A monthly budget starts on December 1, 2026.

- Period starts: December 1.
- Period ends: December 31.
- Only eligible transactions within this range are counted.

A budget created during an existing calendar period must not count transactions dated before its `start_date`.

## 3.4 Budget Utilization

Budget utilization represents the percentage of the budget consumed.

**Formula:**

Utilization Percentage = (Total Spending / Budget Limit) × 100

Example:

- Budget limit = ₹10,000
- Total spending = ₹6,000
- Utilization = 60%

Remaining Amount = Budget Limit − Total Spending

If spending exceeds the limit, the remaining amount can be negative.

Example:

- Budget limit = ₹10,000
- Total spending = ₹12,000
- Remaining amount = −₹2,000
- Utilization = 120%

A negative remaining amount indicates overspending.

## 3.5 Budget Alert Threshold

The `alert_threshold` represents the percentage of budget utilization at which an alert should be triggered.

Default threshold: 80%.

| Utilization | Behavior |
|---|---|
| Below threshold | Threshold not reached |
| Equal to or above threshold | Threshold reached |
| Above 100% | Budget exceeded |

Example:

Budget limit = ₹10,000  
Alert threshold = 80%.

When spending reaches ₹8,000, the threshold is reached.

When spending reaches ₹10,500, the budget is exceeded.

The budget summary API should expose whether the threshold has been reached.

**Proposed notification behavior:** Trigger an alert when utilization crosses the threshold, rather than sending an alert after every subsequent transaction. A notification delivery mechanism and duplicate suppression policy must be coordinated with the notification module.

## 3.6 Budget CRUD Rules

- Every budget belongs to an authenticated user.
- Its category must be valid and accessible to that user.
- Limit amount must be greater than zero.
- Alert threshold must be between 0 and 100.
- End date cannot be earlier than start date.
- Updating a budget must not silently modify historical transactions.
- Deleting a budget must not delete the underlying transactions.

---

# 4. Financial Goal Business Rules

## 4.1 Goal Progress Calculation

Goal progress represents the percentage of the target amount accumulated.

Progress Percentage = (Current Amount / Target Amount) × 100

Example:

- Target amount = ₹100,000
- Current amount = ₹40,000
- Progress = 40%

Remaining Amount = Maximum of (0, Target Amount − Current Amount).

Displayed progress must be capped at 100%.

## 4.2 Contribution Validation

A contribution represents money added towards a financial goal.

Rules:

1. Contribution amount must be greater than zero.
2. The referenced goal must exist.
3. The goal must belong to the authenticated user.
4. The goal must have an eligible status.
5. Contribution date must be valid.
6. Each contribution must be stored as an individual record.

**Recommended status policy:**

| Goal Status | New Contribution |
|---|---|
| active | Allowed |
| paused | Rejected |
| completed | Rejected |

A paused goal should return a business validation error. A completed goal should return a state conflict.

## 4.3 Contribution Updates Goal Progress

When a contribution is successfully recorded:

New Current Amount = Old Current Amount + Contribution Amount.

Example:

- Existing current amount = ₹20,000
- Contribution = ₹5,000
- New current amount = ₹25,000

The contribution record and goal balance update must happen in one database transaction.

If either operation fails, both operations must roll back.

This ensures that the contribution history and current goal balance remain consistent.

## 4.4 Goal Completion

A goal is considered achieved when:

Current Amount >= Target Amount.

When this condition is reached through an accepted contribution, the goal status should automatically become `completed`.

Example:

- Target amount = ₹50,000
- Existing current amount = ₹48,000
- New contribution = ₹2,000
- New current amount = ₹50,000

The goal becomes completed.

**Recommended policy:** Completed goals cannot accept additional contributions. If a user wants to continue saving, they should create a new goal or use an explicitly approved reopening operation.

## 4.5 Paused Goals

A paused goal remains stored but is temporarily inactive.

Recommended behavior:

- Remains visible in goal listings.
- Does not accept new contributions.
- Current amount remains unchanged.
- Descriptive information and target details can be updated.
- Can be reactivated by changing status to `active`.

## 4.6 Goal Updates

- `current_amount` must not be directly editable through the goal update API.
- Contributions are the supported mechanism for increasing the current amount.
- Target amount must remain positive.
- Monthly contribution cannot be negative.
- Priority must be 1, 2, or 3.
- Status must be `active`, `completed`, or `paused`.

**Recommended target-reduction policy:**

If the target amount is reduced below or equal to the current amount, automatically mark the goal as completed.

Example:

- Current amount = ₹60,000
- Old target = ₹100,000
- New target = ₹50,000
- Result: Goal becomes completed.

This prevents an achieved goal from remaining active.

---

# 5. Recurring Transaction Business Rules

## 5.1 Frequency Definitions

A recurring transaction represents an expected repeating financial event.

| Frequency | Meaning |
|---|---|
| weekly | Repeats every 7 days |
| monthly | Repeats every calendar month |
| quarterly | Repeats every 3 calendar months |
| yearly | Repeats every calendar year |

## 5.2 Next Expected Date

The `next_expected_date` represents the next anticipated occurrence.

| Frequency | Calculation |
|---|---|
| Weekly | Previous scheduled date + 7 days |
| Monthly | Previous scheduled date + 1 calendar month |
| Quarterly | Previous scheduled date + 3 calendar months |
| Yearly | Previous scheduled date + 1 calendar year |

For monthly and yearly calculations, if the target month does not contain the original day, use the last day of that month.

Examples:

| Previous Date | Frequency | Next Date |
|---|---|---|
| 2026-12-02 | Weekly | 2026-12-09 |
| 2026-01-31 | Monthly | 2026-02-28 |
| 2026-01-31 | Quarterly | 2026-04-30 |
| 2024-02-29 | Yearly | 2025-02-28 |

**Important implementation consideration:** The supplied database design contains only `next_expected_date`; it does not contain a separate original schedule anchor. Therefore, the implementation must explicitly define whether future dates are calculated iteratively from the previous expected date or whether an additional anchor field is required to preserve the original day across month-end adjustments.

## 5.3 Initial Expected Date

Recommended behavior:

**Manual creation:**
- Require the user to provide `next_expected_date`.
- Validate the supplied date.

**AI detection:**
- Derive the expected date from the detected transaction pattern.
- If the pattern cannot reliably determine the date, do not create an automatically scheduled recurrence until the date can be established.

The final policy should be coordinated with the AI detection workflow.

## 5.4 Manual Detection

When `detection_method = manual`:

- The user explicitly creates the recurring transaction.
- The user supplies the amount and frequency.
- Merchant, account, category, and next expected date may be supplied.
- The record is marked as manually detected.

## 5.5 AI Detection

When `detection_method = AI`:

- The record originates from an AI-based detection process.
- The detection process identifies repeated transaction patterns.
- The resulting record stores the identified amount and frequency.
- Merchant, account, category, and next expected date may be included when available.

The AI detection algorithm, confidence score, minimum matching transaction count, and approval workflow are not specified in the supplied database design.

These must be defined with the AI/transaction module owners before implementing automated detection.

## 5.6 Recurring Transaction Updates

- Amount must be greater than zero.
- Frequency must be one of the supported values.
- Merchant cannot exceed 255 characters.
- Account and category references must be valid when supplied.
- Updating the recurring record must not rewrite historical transactions.
- Updating frequency or amount must not silently modify the original transaction history.

**Recommended API policy:** Users can update merchant, account, category, amount, frequency, and next expected date.

`detection_method` is immutable because it records the origin of the recurrence.

## 5.7 Deletion

Deleting a recurring transaction removes the recurrence definition.

It must not delete historical transactions previously associated with that recurrence.

---

# 6. API Contracts

**Proposed base path:** `/api/v1`

The base path must be verified against the existing application router configuration before implementation.

All endpoints require authentication.

The authenticated user's identity must come from the authentication context. The API must not trust a client-supplied `user_id`.

Monetary values should be represented as decimal strings in API examples to preserve precision.

## 6.1 Budget Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/budgets` | Create budget |
| GET | `/budgets` | List user budgets |
| GET | `/budgets/{budget_id}` | Get budget |
| PATCH | `/budgets/{budget_id}` | Update budget |
| DELETE | `/budgets/{budget_id}` | Delete budget |
| GET | `/budgets/{budget_id}/summary` | Get budget summary |

### Create Budget

`POST /api/v1/budgets`

Request:

```json
{
  "category_id": "11111111-1111-4111-8111-111111111111",
  "limit_amount": "10000.00",
  "period": "monthly",
  "start_date": "2026-12-01",
  "end_date": "2026-12-31",
  "alert_threshold": "80.00"
}
```

Response: `201 Created`

```json
{
  "id": "22222222-2222-4222-8222-222222222222",
  "user_id": "33333333-3333-4333-8333-333333333333",
  "category_id": "11111111-1111-4111-8111-111111111111",
  "limit_amount": "10000.00",
  "period": "monthly",
  "start_date": "2026-12-01",
  "end_date": "2026-12-31",
  "alert_threshold": "80.00",
  "created_at": "2026-12-01T10:00:00Z"
}
```

### List Budgets

`GET /api/v1/budgets`

Returns all budgets belonging to the authenticated user.

### Get Budget

`GET /api/v1/budgets/{budget_id}`

Returns the selected budget. Resources belonging to another user must not be exposed.

### Update Budget

`PATCH /api/v1/budgets/{budget_id}`

Request:

```json
{
  "limit_amount": "12000.00",
  "alert_threshold": "85.00"
}
```

Response: `200 OK`

Returns the updated budget.

### Delete Budget

`DELETE /api/v1/budgets/{budget_id}`

Response: `204 No Content`

### Budget Summary

`GET /api/v1/budgets/{budget_id}/summary`

Response: `200 OK`

```json
{
  "budget_id": "22222222-2222-4222-8222-222222222222",
  "limit_amount": "10000.00",
  "total_spent": "6500.00",
  "remaining_amount": "3500.00",
  "utilization_percentage": "65.00",
  "alert_threshold": "80.00",
  "threshold_reached": false,
  "budget_exceeded": false,
  "period": "monthly",
  "period_start": "2026-12-01",
  "period_end": "2026-12-31"
}
```

The summary is calculated from eligible transactions. It is a derived API response, not a separate database table.

## 6.2 Financial Goal Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/goals` | Create goal |
| GET | `/goals` | List goals |
| GET | `/goals/{goal_id}` | Get goal |
| PATCH | `/goals/{goal_id}` | Update goal |
| DELETE | `/goals/{goal_id}` | Delete goal |
| GET | `/goals/{goal_id}/contributions` | List contributions |
| POST | `/goals/{goal_id}/contributions` | Add contribution |

### Create Goal

`POST /api/v1/goals`

Request:

```json
{
  "title": "Emergency Fund",
  "description": "Build an emergency savings fund",
  "target_amount": "100000.00",
  "monthly_contribution": "10000.00",
  "target_date": "2027-12-31",
  "priority": 1,
  "status": "active"
}
```

Response: `201 Created`

```json
{
  "id": "44444444-4444-4444-8444-444444444444",
  "user_id": "33333333-3333-4333-8333-333333333333",
  "title": "Emergency Fund",
  "description": "Build an emergency savings fund",
  "target_amount": "100000.00",
  "current_amount": "0.00",
  "monthly_contribution": "10000.00",
  "target_date": "2027-12-31",
  "priority": 1,
  "status": "active",
  "created_at": "2026-12-01T10:00:00Z"
}
```

### List Goals

`GET /api/v1/goals`

Returns goals belonging to the authenticated user.

### Get Goal

`GET /api/v1/goals/{goal_id}`

Returns the selected goal.

### Update Goal

`PATCH /api/v1/goals/{goal_id}`

Request:

```json
{
  "monthly_contribution": "12000.00",
  "priority": 2
}
```

Response: `200 OK`

Returns the updated goal.

`current_amount` must not be accepted in this request.

### Delete Goal

`DELETE /api/v1/goals/{goal_id}`

Response: `204 No Content`

**Data integrity policy:** Prefer restricting deletion when contribution records exist, unless the team explicitly approves an archival or cascading deletion policy. Verify the actual foreign-key configuration.

### Add Contribution

`POST /api/v1/goals/{goal_id}/contributions`

Request:

```json
{
  "amount": "5000.00",
  "contribution_date": "2026-12-02T10:00:00Z"
}
```

Response: `201 Created`

```json
{
  "id": "55555555-5555-4555-8555-555555555555",
  "goal_id": "44444444-4444-4444-8444-444444444444",
  "amount": "5000.00",
  "contribution_date": "2026-12-02T10:00:00Z",
  "created_at": "2026-12-02T10:00:00Z"
}
```

The goal's `current_amount` must be updated within the same database transaction.

### List Contributions

`GET /api/v1/goals/{goal_id}/contributions`

Returns contribution records for the specified goal, provided the goal belongs to the authenticated user.

## 6.3 Recurring Transaction Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/recurring-transactions` | Create recurrence |
| GET | `/recurring-transactions` | List recurrences |
| GET | `/recurring-transactions/{recurring_id}` | Get recurrence |
| PATCH | `/recurring-transactions/{recurring_id}` | Update recurrence |
| DELETE | `/recurring-transactions/{recurring_id}` | Delete recurrence |

### Create Recurring Transaction

`POST /api/v1/recurring-transactions`

Request:

```json
{
  "account_id": "66666666-6666-4666-8666-666666666666",
  "category_id": "11111111-1111-4111-8111-111111111111",
  "merchant": "Netflix",
  "amount": "649.00",
  "frequency": "monthly",
  "next_expected_date": "2027-01-02",
  "detection_method": "manual"
}
```

Response: `201 Created`

```json
{
  "id": "77777777-7777-4777-8777-777777777777",
  "user_id": "33333333-3333-4333-8333-333333333333",
  "account_id": "66666666-6666-4666-8666-666666666666",
  "category_id": "11111111-1111-4111-8111-111111111111",
  "merchant": "Netflix",
  "amount": "649.00",
  "frequency": "monthly",
  "next_expected_date": "2027-01-02",
  "detection_method": "manual",
  "created_at": "2026-12-02T10:00:00Z"
}
```

### List Recurring Transactions

`GET /api/v1/recurring-transactions`

Returns recurrence records belonging to the authenticated user.

### Get Recurring Transaction

`GET /api/v1/recurring-transactions/{recurring_id}`

Returns the selected recurrence.

### Update Recurring Transaction

`PATCH /api/v1/recurring-transactions/{recurring_id}`

Request:

```json
{
  "amount": "699.00",
  "frequency": "monthly",
  "next_expected_date": "2027-01-02"
}
```

Response: `200 OK`

Returns the updated recurrence.

`detection_method` must not be included in the user-facing update schema.

### Delete Recurring Transaction

`DELETE /api/v1/recurring-transactions/{recurring_id}`

Response: `204 No Content`

Deleting a recurrence must not delete its historical transactions.

---

# 7. Validation and Error Handling

All modules should follow consistent HTTP status codes.

| Status | Meaning | Example |
|---|---|---|
| 400 | Invalid business operation | Contribution to paused goal |
| 401 | Authentication required | Missing or invalid authentication |
| 403 | Authenticated but not permitted | Authorization policy violation |
| 404 | Resource not found or inaccessible | Budget belongs to another user |
| 409 | Resource state conflict | Contribution to completed goal |
| 422 | Request validation failure | Negative amount or invalid period |
| 500 | Unexpected server error | Unhandled internal failure |

### Standard validation error

```json
{
  "detail": [
    {
      "type": "greater_than",
      "loc": ["body", "limit_amount"],
      "msg": "Input should be greater than 0"
    }
  ]
}
```

### Business error

```json
{
  "detail": {
    "code": "GOAL_NOT_ACTIVE",
    "message": "Contributions can only be added to active goals."
  }
}
```

### Important Error Scenarios

| Module | Scenario | Expected Result |
|---|---|---|
| Budget | Negative limit | 422 |
| Budget | Invalid period | 422 |
| Budget | End date before start date | 422 |
| Budget | Invalid category | 422 or 404 according to category policy |
| Budget | Budget inaccessible | 404 |
| Goal | Empty title | 422 |
| Goal | Non-positive target | 422 |
| Goal | Invalid priority | 422 |
| Goal | Invalid status | 422 |
| Goal | Zero or negative contribution | 422 |
| Goal | Contribution to paused goal | 400 |
| Goal | Contribution to completed goal | 409 |
| Goal | Goal inaccessible | 404 |
| Recurring | Invalid frequency | 422 |
| Recurring | Non-positive amount | 422 |
| Recurring | Invalid account/category | 422 or 404 according to resource policy |
| Recurring | Recurrence inaccessible | 404 |

---

# 8. Cross-Cutting Rules

## 8.1 Authentication and Ownership

- Every financial planning resource belongs to an authenticated user, directly or through its parent resource.
- `user_id` must be obtained from the authentication context.
- Clients must not be allowed to create or update resources for another user by supplying a different `user_id`.
- Every read, update, and delete operation must enforce ownership.
- When a resource belongs to another user, return 404 to avoid exposing its existence.

## 8.2 Monetary Precision

- Use Python `Decimal` rather than floating-point arithmetic.
- Database monetary columns use `NUMERIC(15,2)`.
- Amounts must respect the two-decimal precision limit.
- Calculations must retain decimal precision.
- Percentage display must use a consistent rounding policy.

## 8.3 Date and Time

- Database `DATE` fields use ISO date format: `YYYY-MM-DD`.
- Database `TIMESTAMPTZ` fields use timezone-aware ISO 8601 timestamps.
- Store timestamps consistently in UTC.
- Use the user's configured timezone for calendar-based budget periods.

The supplied database design does not identify a user timezone field. Confirm whether this information already exists in the user profile or whether a timezone configuration is needed.

## 8.4 Database Consistency

- Contribution creation and goal balance updates must be atomic.
- Budget summaries must be calculated from eligible transactions.
- Historical transactions must not be modified when a budget or recurring definition changes.
- Every operation must enforce user ownership.
- Database constraints and Pydantic validations should complement each other.

---

# 9. Business Decision Log

The following are Developer 3's recommended decisions. They are proposals for team review, not claims that the business has already approved them.

| # | Decision | Recommended Resolution | Reason | Approval |
|---|---|---|---|---|
| 1 | Which transactions count as expenses? | Expense type, valid status, matching category and date range. Exclude income and transfers. | Accurate budget calculation. | Pending transaction owner |
| 2 | Weekly period boundaries? | Monday to Sunday. | Consistent calendar reporting. | Proposed |
| 3 | Which timezone applies? | User-configured timezone for calendar boundaries; UTC for stored timestamps. | Correct local reporting. | Pending user module owner |
| 4 | Contributions to paused goals? | Reject with 400. | Paused goals should not accumulate contributions. | Proposed |
| 5 | Contributions to completed goals? | Reject with 409. | Prevent changes after completion. | Proposed |
| 6 | Target reduced below current amount? | Automatically mark goal completed. | The revised target has already been achieved. | Proposed |
| 7 | Delete goals with contributions? | Restrict deletion when contributions exist unless archival policy is approved. | Preserve financial history. | Pending database owner |
| 8 | Initial recurring expected date? | Require for manual creation; derive from transaction history for AI detection. | Different creation workflows. | Pending AI/transaction owner |
| 9 | Can detection method change? | No. Treat as immutable provenance. | Preserve record origin. | Proposed |
| 10 | AI confidence and approval rules? | Define a minimum confidence threshold; send uncertain detections for review. | Reduce false detections. | Pending AI owner |
| 11 | Repeated budget alerts? | Trigger on threshold crossing, with duplicate suppression. | Avoid notification spam. | Pending notification owner |

### 9.1 Approval Process

Each proposal should be reviewed by the relevant module owner.

The team should record:

- Whether the proposed rule is accepted.
- Any modification required.
- The final agreed behavior.
- The person or module responsible for implementation.

No unresolved business rule should be silently implemented as an assumption.

### 9.2 Implementation Dependencies

| Dependency | Required Information |
|---|---|
| Transactions module | Transaction type, status, category and transaction date fields |
| Users module | Whether user timezone is available |
| Categories module | Category ownership and validation behavior |
| Goals database model | Contribution foreign-key deletion behavior |
| AI detection module | Detection confidence, matching rules and approval workflow |
| Notification module | Alert delivery and duplicate suppression |

---

# 10. Suggested Implementation Mapping

The existing LedgerMind module structure provides separate layers for each financial planning feature.

```text
backend/
└── app/
    └── modules/
        ├── budgets/
        │   ├── model.py
        │   ├── repository.py
        │   ├── router.py
        │   ├── schema.py
        │   └── service.py
        │
        ├── goals/
        │   ├── model.py
        │   ├── repository.py
        │   ├── router.py
        │   ├── schema.py
        │   └── service.py
        │
        └── recurring_transactions/
            ├── model.py
            ├── repository.py
            ├── router.py
            ├── schema.py
            └── service.py
```

### Layer Responsibilities

| Layer | Responsibility |
|---|---|
| Router | HTTP methods, endpoints, authentication dependencies and response codes |
| Schema | Request and response validation and serialization |
| Service | Business rules, calculations and workflows |
| Repository | Database queries and persistence |
| Model | Database table representation |

### Examples

**Budget module**
- Service: calculate utilization and remaining budget.
- Repository: retrieve eligible expense transactions.
- Router: expose budget CRUD and summary endpoints.

**Goal module**
- Service: calculate progress, validate contributions and handle completion.
- Repository: retrieve goals and persist contributions.
- Router: expose goal and contribution endpoints.

**Recurring transaction module**
- Service: calculate expected dates and validate recurrence updates.
- Repository: retrieve and persist recurring transaction records.
- Router: expose recurring transaction CRUD endpoints.

---


