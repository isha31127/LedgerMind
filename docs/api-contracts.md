# Account, Category, and Transaction API Contracts

**Status:** Draft — specification aligned with LM-05 schemas and `docs/database-design.md`  
**Modules:** Accounts, Transaction Categories, Transactions  
**API Prefix:** `/api/v1`  
**Implementation Status:** Endpoints, services, repositories, and authentication dependencies are not yet implemented; Pydantic schemas (LM-05) and database pool scaffolding (LM-02) exist in the backend.

---

## 1. Overview

This document defines the REST API contracts for the **Accounts**, **Categories**, and **Transactions** modules of **LedgerMind**.

It serves as the shared interface specification for frontend and backend developers and is derived directly from:

- [database-design.md](./database-design.md) (Sections 2.3, 2.5, 2.6, 8, and 9)
- [financial_planning_contracts.md](./financial_planning_contracts.md) (shared conventions, INR-only MVP rule, and non-disclosing `404` ownership pattern)
- [user-stories.md](./user-stories.md) (US-06, US-08 to US-11, US-15, US-16)
- Implemented LM-05 Pydantic schemas in `backend/app/modules/{accounts,categories,transactions}/schema.py` and `backend/app/schemas/{enums,validators}.py`

---

## 2. API Conventions

| Convention | Specification |
|---|---|
| Base Path | `/api/v1` (registered in `backend/app/main.py` via `api_router`) |
| Content Type | `application/json` (UTF-8) for all request and response bodies |
| Identifiers | UUID v4 strings (`UUID`) |
| Monetary Values | Fixed-point `NUMERIC(15,2)` serialized as decimal strings (e.g., `"12500.75"`) or exact JSON decimals; max 13 integer digits and 2 fractional digits (`<= 9999999999999.99`). Never use binary floats for financial calculations. |
| Timestamps | ISO 8601 `TIMESTAMPTZ` in UTC (e.g., `"2026-12-03T10:15:30Z"`) |
| Currency | 3-letter uppercase alphabetic code (`CHAR(3)`), default `"INR"`. Lowercase valid 3-letter codes (e.g., `"usd"`) are normalized to uppercase (`"USD"`). Note: LedgerMind MVP business rules restrict financial planning calculations to INR only (see `financial_planning_contracts.md` §2.2). |
| Partial Updates | `PATCH` semantics: omitted fields remain unchanged; explicitly supplied `null` clears nullable fields and is rejected on `NOT NULL` fields. |
| Strict Payloads | Request schemas inherit `RequestSchema` (`extra="forbid"`), rejecting unknown, database-generated (`id`, `created_at`), or immutable fields. |

### Resource Endpoints Summary

| Module | Method | Endpoint | Purpose | Success Status |
|---|---|---|---|---|
| Accounts | `POST` | `/api/v1/accounts` | Create an account | `201 Created` |
| Accounts | `GET` | `/api/v1/accounts` | List authenticated user's accounts | `200 OK` |
| Accounts | `GET` | `/api/v1/accounts/{account_id}` | Get account by ID | `200 OK` |
| Accounts | `PATCH` | `/api/v1/accounts/{account_id}` | Partially update an account | `200 OK` |
| Accounts | `DELETE` | `/api/v1/accounts/{account_id}` | Delete an account | `204 No Content` |
| Categories | `POST` | `/api/v1/categories` | Create a custom category | `201 Created` |
| Categories | `GET` | `/api/v1/categories` | List system and user categories | `200 OK` |
| Categories | `GET` | `/api/v1/categories/{category_id}` | Get category by ID | `200 OK` |
| Categories | `PATCH` | `/api/v1/categories/{category_id}` | Partially update a custom category | `200 OK` |
| Categories | `DELETE` | `/api/v1/categories/{category_id}` | Delete a custom category | `204 No Content` |
| Statements | `POST` | `/api/v1/statements/upload` | Upload and validate a bank statement file | `201 Created` |
| Statements | `GET` | `/api/v1/statements` | List authenticated user's statement upload metadata | `200 OK` |
| Statements | `GET` | `/api/v1/statements/{statement_upload_id}` | Get statement upload metadata by ID | `200 OK` |
| Statements | `PATCH` | `/api/v1/statements/{statement_upload_id}/status` | Transition upload status for an owned statement | `200 OK` |
| Transactions | `POST` | `/api/v1/transactions` | Create a transaction | `201 Created` |
| Transactions | `GET` | `/api/v1/transactions` | List authenticated user's transactions | `200 OK` |
| Transactions | `GET` | `/api/v1/transactions/{transaction_id}` | Get transaction by ID | `200 OK` |
| Transactions | `PATCH` | `/api/v1/transactions/{transaction_id}` | Partially update a transaction | `200 OK` |
| Transactions | `DELETE` | `/api/v1/transactions/{transaction_id}` | Delete a transaction | `204 No Content` |

---

## 3. Authentication

All Account, Category, and Transaction endpoints **require authentication**.

- **Mechanism:** HTTP Bearer token in the `Authorization` header:
  ```http
  Authorization: Bearer <access_token>
  ```
- **Identity Resolution:** The authenticated user's `user_id` (`UUID`) is resolved server-side from the authentication dependency (`backend/app/core/dependencies.py` / `backend/app/core/security.py`, using `pyjwt` per `backend/pyproject.toml`).
- **Client Input Restriction:** Clients must **never** be trusted to set or override another user's `user_id` through API requests (see Section 11 regarding LM-05 `Create` schema alignment).
- **Unauthenticated Requests:** Missing, malformed, expired, or revoked tokens return `401 Unauthorized`.

*(Note: `backend/app/modules/auth/`, `backend/app/core/security.py`, and `backend/app/core/dependencies.py` are not yet implemented.)*

---

## 4. Common Response Structure

### 4.1 Single-Resource Responses
Create (`201 Created`), retrieve (`200 OK`), and update (`200 OK`) endpoints return the serialized Pydantic response model directly (`AccountResponse`, `CategoryResponse`, or `TransactionResponse`).

### 4.2 Delete Responses
Delete endpoints return `204 No Content` with an empty response body.

### 4.3 Paginated List Responses
List endpoints (`GET /accounts`, `GET /categories`, `GET /transactions`) return a consistent pagination envelope *(proposed standard; pagination schema not yet added to `backend/app/schemas/`)*.

| Field | Type | Description |
|---|---|---|
| `items` | `array` | Array of resource response objects for the current page |
| `total` | `integer` | Total number of matching records accessible to the user |
| `page` | `integer` | Current 1-based page number |
| `page_size` | `integer` | Number of items requested per page |
| `total_pages` | `integer` | Total number of pages (`0` when `total == 0`) |

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "page_size": 20,
  "total_pages": 0
}
```

---

## 5. Common Error Responses

All modules follow FastAPI's standard error structure (`{"detail": ...}`), matching [financial_planning_contracts.md](./financial_planning_contracts.md) §7.

| HTTP Status | Meaning | Typical Causes |
|---|---|---|
| `400 Bad Request` | Invalid business operation or malformed query/filter logic | `start_date` after `end_date`; malformed request semantics not caught by schema types |
| `401 Unauthorized` | Missing or invalid authentication credentials | Missing `Authorization` header, expired/invalid JWT |
| `403 Forbidden` | Authenticated caller is not allowed to perform this action | Attempting to update/delete a shared system category (`is_system = true`) |
| `404 Not Found` | Resource does not exist or is not accessible to the caller | Unknown ID, or private resource belonging to another user (non-disclosing) |
| `409 Conflict` | Resource state or relational integrity conflict | Deleting an account/category still referenced by transactions/budgets; duplicate category name |
| `422 Unprocessable Entity` | Request payload, path UUID, or query parameter failed Pydantic/FastAPI validation | Zero/negative amount, >2 decimal places, invalid enum, extra forbidden field, invalid UUID |
| `500 Internal Server Error` | Unexpected server or unhandled database error | Unhandled backend/database failure (sanitized; never exposes credentials or SQL details) |

### Error JSON Examples

#### `400 Bad Request`
```json
{
  "detail": "start_date cannot be later than end_date."
}
```

#### `401 Unauthorized`
```json
{
  "detail": "Not authenticated."
}
```

#### `403 Forbidden`
```json
{
  "detail": "System categories cannot be modified or deleted."
}
```

#### `404 Not Found`
```json
{
  "detail": "Account not found."
}
```

#### `409 Conflict`
```json
{
  "detail": "Cannot delete account because existing transactions reference it."
}
```

#### `422 Unprocessable Entity` (FastAPI / Pydantic v2 validation error format)
```json
{
  "detail": [
    {
      "type": "greater_than",
      "loc": ["body", "amount"],
      "msg": "Input should be greater than 0",
      "input": "0.00",
      "ctx": {
        "gt": "0"
      }
    }
  ]
}
```

#### `500 Internal Server Error`
```json
{
  "detail": "An unexpected internal error occurred."
}
```

---

## 6. Account API Contracts

Backed by table `accounts` (`docs/database-design.md` §2.3) and schemas in `backend/app/modules/accounts/schema.py`.

### Account Fields & Constraints (`AccountCreate`, `AccountUpdate`, `AccountResponse`)

| Field | Type | Create | Update (`PATCH`) | Response | Constraints |
|---|---|---|---|---|---|
| `id` | `UUID` | Excluded | Forbidden | Required | Primary key (server/DB generated) |
| `user_id` | `UUID` | See §11 | Forbidden | Required | Owner FK → `users.id` |
| `name` | `string` | Required | Optional (non-null) | Required | Stripped, length `1..100` (`VARCHAR(100)`) |
| `account_type` | `AccountType` | Required | Optional (non-null) | Required | `bank` \| `credit_card` \| `upi_wallet` \| `cash` |
| `balance` | `Decimal` | Optional (`"0.00"`) | Optional (non-null) | Required | `NUMERIC(15,2)`: max 13 integer digits, max 2 decimal places, finite |
| `currency` | `string` | Optional (`"INR"`) | Optional (non-null) | Required | `CHAR(3)`: 3 ASCII letters, uppercased |
| `created_at` | `datetime` | Excluded | Forbidden | Required | UTC `TIMESTAMPTZ` (DB default `NOW()`) |

---

### 6.1 Create Account

- **Method & URL:** `POST /api/v1/accounts`
- **Description:** Creates a new financial account for the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:** None.
- **Query Parameters:** None.
- **Request Body (`AccountCreate` — see §11 regarding `user_id`):**
  ```json
  {
    "name": "HDFC Savings",
    "account_type": "bank",
    "balance": "25000.50",
    "currency": "INR"
  }
  ```
- **Success Status:** `201 Created`
- **Response Body (`AccountResponse`):**
  ```json
  {
    "id": "11111111-2222-4333-8444-555555555555",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "name": "HDFC Savings",
    "account_type": "bank",
    "balance": "25000.50",
    "currency": "INR",
    "created_at": "2026-12-03T10:00:00Z"
  }
  ```
- **Error Responses:** `401 Unauthorized`, `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 6.2 List Accounts

- **Method & URL:** `GET /api/v1/accounts`
- **Description:** Returns a paginated list of accounts owned by the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:** None.
- **Query Parameters:**
  - `transaction_type` (`CategoryTransactionType`, optional) — Filter by `debit`, `credit`, or `both`.
  - `page` (`integer`, optional, default `1`, `>= 1`)
  - `page_size` (`integer`, optional, default `20`, `1..100`)
- **Request Body:** None.
- **Success Status:** `200 OK`
- **Response Body:**
  ```json
  {
    "items": [
      {
        "id": "11111111-2222-4333-8444-555555555555",
        "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
        "name": "HDFC Savings",
        "account_type": "bank",
        "balance": "25000.50",
        "currency": "INR",
        "created_at": "2026-12-03T10:00:00Z"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20,
    "total_pages": 1
  }
  ```
- **Error Responses:** `401 Unauthorized`, `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 6.3 Get Account by ID

- **Method & URL:** `GET /api/v1/accounts/{account_id}`
- **Description:** Retrieves a specific account owned by the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `account_id` (`UUID`, required) — Target account ID.
- **Query Parameters:** None.
- **Request Body:** None.
- **Success Status:** `200 OK`
- **Response Body (`AccountResponse`):**
  ```json
  {
    "id": "11111111-2222-4333-8444-555555555555",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "name": "HDFC Savings",
    "account_type": "bank",
    "balance": "25000.50",
    "currency": "INR",
    "created_at": "2026-12-03T10:00:00Z"
  }
  ```
- **Error Responses:** `401 Unauthorized`, `404 Not Found` (not found or owned by another user), `422 Unprocessable Entity` (invalid UUID), `500 Internal Server Error`.

---

### 6.4 Update Account

- **Method & URL:** `PATCH /api/v1/accounts/{account_id}`
- **Description:** Partially updates permitted fields of an account owned by the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `account_id` (`UUID`, required) — Target account ID.
- **Query Parameters:** None.
- **Request Body (`AccountUpdate` — at least one updatable field recommended; `null` rejected on all fields):**
  ```json
  {
    "name": "HDFC Salary Account",
    "balance": "30000.00"
  }
  ```
- **Success Status:** `200 OK`
- **Response Body (`AccountResponse`):**
  ```json
  {
    "id": "11111111-2222-4333-8444-555555555555",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "name": "HDFC Salary Account",
    "account_type": "bank",
    "balance": "30000.00",
    "currency": "INR",
    "created_at": "2026-12-03T10:00:00Z"
  }
  ```
- **Error Responses:** `401 Unauthorized`, `404 Not Found`, `422 Unprocessable Entity` (e.g., `null` value, invalid `account_type`/`currency`/`balance`, or forbidden field such as `id`/`user_id`/`created_at`), `500 Internal Server Error`.

---

### 6.5 Delete Account

- **Method & URL:** `DELETE /api/v1/accounts/{account_id}`
- **Description:** Deletes an account owned by the authenticated user. Per `docs/user-stories.md` (US-10), unsafe cascading deletion is prevented when dependent records reference the account.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `account_id` (`UUID`, required) — Target account ID.
- **Query Parameters:** None.
- **Request Body:** None.
- **Success Status:** `204 No Content`
- **Response Body:** Empty.
- **Error Responses:** `401 Unauthorized`, `404 Not Found`, `409 Conflict` (transactions, statements, or recurring transactions reference this account), `422 Unprocessable Entity`, `500 Internal Server Error`.

---

## 7. Category API Contracts

Backed by table `transaction_categories` (`docs/database-design.md` §2.5) and schemas in `backend/app/modules/categories/schema.py`.

### Category Ownership Model (`docs/database-design.md` §2.5 & US-15)
`transaction_categories` supports **both** shared system categories and user-specific custom categories:
- **System categories:** `is_system = TRUE` and `user_id IS NULL`. Readable and usable by all authenticated users; cannot be edited or deleted by normal users.
- **Custom categories:** `is_system = FALSE` and `user_id = <owner_user_id>`. Readable, editable, and deletable only by the owning user.

### Category Fields & Constraints (`CategoryCreate`, `CategoryUpdate`, `CategoryResponse`)

| Field | Type | Create | Update (`PATCH`) | Response | Constraints |
|---|---|---|---|---|---|
| `id` | `UUID` | Excluded | Forbidden | Required | Primary key (server/DB generated) |
| `user_id` | `UUID \| null` | See §11 | Forbidden | Nullable | `null` for system categories; owner `UUID` for custom categories |
| `name` | `string` | Required | Optional (non-null) | Required | Stripped, length `1..60` (`VARCHAR(60)`) |
| `transaction_type` | `CategoryTransactionType` | Required | Optional (non-null) | Required | `debit` \| `credit` \| `both` |
| `is_system` | `boolean` | Optional (`false`) | Forbidden | Required | Always `false` for user-created categories |
| `created_at` | `datetime` | Excluded | Forbidden | Required | UTC `TIMESTAMPTZ` (DB default `NOW()`) |

---

### 7.1 Create Category

- **Method & URL:** `POST /api/v1/categories`
- **Description:** Creates a custom transaction category owned by the authenticated user (`is_system = false`).
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:** None.
- **Query Parameters:** None.
- **Request Body (`CategoryCreate` — see §11 regarding `user_id` and `is_system`):**
  ```json
  {
    "name": "Coffee & Snacks",
    "transaction_type": "debit"
  }
  ```
- **Success Status:** `201 Created`
- **Response Body (`CategoryResponse`):**
  ```json
  {
    "id": "22222222-3333-4444-8555-666666666666",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "name": "Coffee & Snacks",
    "transaction_type": "debit",
    "is_system": false,
    "created_at": "2026-12-03T10:05:00Z"
  }
  ```
- **Error Responses:** `401 Unauthorized`, `403 Forbidden` (if a non-admin attempts to create a system category), `409 Conflict` (duplicate category name for the same user, per US-15), `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 7.2 List Categories

- **Method & URL:** `GET /api/v1/categories`
- **Description:** Returns a paginated list of all categories accessible to the authenticated user (shared system categories where `is_system = true` and `user_id IS NULL`, plus the user's own custom categories).
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:** None.
- **Query Parameters:**
  - `transaction_type` (`CategoryTransactionType`, optional) — Filter by `debit`, `credit`, or `both`.
  - `page` (`integer`, optional, default `1`, `>= 1`)
  - `page_size` (`integer`, optional, default `20`, `1..100`)
- **Request Body:** None.
- **Success Status:** `200 OK`
- **Response Body:**
  ```json
  {
    "items": [
      {
        "id": "00000000-0000-4000-8000-000000000001",
        "user_id": null,
        "name": "Groceries",
        "transaction_type": "debit",
        "is_system": true,
        "created_at": "2026-12-01T00:00:00Z"
      },
      {
        "id": "22222222-3333-4444-8555-666666666666",
        "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
        "name": "Coffee & Snacks",
        "transaction_type": "debit",
        "is_system": false,
        "created_at": "2026-12-03T10:05:00Z"
      }
    ],
    "total": 2,
    "page": 1,
    "page_size": 20,
    "total_pages": 1
  }
  ```
- **Error Responses:** `401 Unauthorized`, `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 7.3 Get Category by ID

- **Method & URL:** `GET /api/v1/categories/{category_id}`
- **Description:** Retrieves a category by ID if it is a shared system category or a custom category owned by the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `category_id` (`UUID`, required) — Target category ID.
- **Query Parameters:** None.
- **Request Body:** None.
- **Success Status:** `200 OK`
- **Response Body (`CategoryResponse`):**
  ```json
  {
    "id": "22222222-3333-4444-8555-666666666666",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "name": "Coffee & Snacks",
    "transaction_type": "debit",
    "is_system": false,
    "created_at": "2026-12-03T10:05:00Z"
  }
  ```
- **Error Responses:** `401 Unauthorized`, `404 Not Found` (not found or custom category owned by another user), `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 7.4 Update Category

- **Method & URL:** `PATCH /api/v1/categories/{category_id}`
- **Description:** Partially updates a custom category owned by the authenticated user. System categories (`is_system = true`) cannot be updated by normal users.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `category_id` (`UUID`, required) — Target category ID.
- **Query Parameters:** None.
- **Request Body (`CategoryUpdate`):**
  ```json
  {
    "name": "Cafes & Dining",
    "transaction_type": "both"
  }
  ```
- **Success Status:** `200 OK`
- **Response Body (`CategoryResponse`):**
  ```json
  {
    "id": "22222222-3333-4444-8555-666666666666",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "name": "Cafes & Dining",
    "transaction_type": "both",
    "is_system": false,
    "created_at": "2026-12-03T10:05:00Z"
  }
  ```
- **Error Responses:** `401 Unauthorized`, `403 Forbidden` (target is a shared system category), `404 Not Found` (missing or belongs to another user), `409 Conflict` (duplicate name, or changing `transaction_type` of an in-use category to anything other than `both`), `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 7.5 Delete Category

- **Method & URL:** `DELETE /api/v1/categories/{category_id}`
- **Description:** Deletes a custom category owned by the authenticated user. System categories cannot be deleted by normal users. If the category is referenced by existing transactions, recurring transactions, or budgets, pass `reassign_to` to atomically move those records to another accessible category of matching type (or `both`) before deleting.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `category_id` (`UUID`, required) — Target category ID.
- **Query Parameters:**
  - `reassign_to` (`UUID`, optional) — Accessible replacement category ID (`debit`/`credit` must match or be `both`).
- **Request Body:** None.
- **Success Status:** `204 No Content`
- **Response Body:** Empty.
- **Error Responses:** `400 Bad Request` (`reassign_to` equals `category_id` or has an incompatible `transaction_type`), `401 Unauthorized`, `403 Forbidden` (target is a shared system category), `404 Not Found` (category or `reassign_to` missing/unowned), `409 Conflict` (referenced without `reassign_to`, or budget conflict on replacement category), `422 Unprocessable Entity`, `500 Internal Server Error`.

---

## 8. Transaction API Contracts

Backed by table `transactions` (`docs/database-design.md` §2.6) and schemas in `backend/app/modules/transactions/schema.py`.

### Transaction Fields & Constraints (`TransactionCreate`, `TransactionUpdate`, `TransactionResponse`)

| Field | Type | Create | Update (`PATCH`) | Response | Constraints |
|---|---|---|---|---|---|
| `id` | `UUID` | Excluded | Forbidden | Required | Primary key (server/DB generated) |
| `user_id` | `UUID` | See §11 | Forbidden | Required | Owner FK → `users.id` |
| `account_id` | `UUID` | Required | Optional (non-null) | Required | FK → `accounts.id` (must belong to user) |
| `statement_id` | `UUID \| null` | Optional (`null`) | Optional (nullable) | Nullable | Nullable FK → `statement_uploads.id` (must belong to user) |
| `category_id` | `UUID \| null` | Optional (`null`) | Optional (nullable) | Nullable | Nullable FK → `transaction_categories.id` (system or owned) |
| `amount` | `Decimal` | Required | Optional (non-null) | Required | `NUMERIC(15,2) > 0` (`0.01` to `9999999999999.99`, max 2 decimal places) |
| `transaction_type` | `TransactionType` | Required | Optional (non-null) | Required | `debit` \| `credit` |
| `merchant` | `string \| null` | Optional (`null`) | Optional (nullable) | Nullable | Stripped, length `0..255` (`VARCHAR(255)`) |
| `description` | `string \| null` | Optional (`null`) | Optional (nullable) | Nullable | Free-form `TEXT` |
| `transaction_date` | `datetime` | Required | Optional (non-null) | Required | UTC `TIMESTAMPTZ` |
| `source` | `TransactionSource` | Required | Optional (non-null) | Required | `CSV` \| `XLSX` \| `PDF` \| `manual` \| `API` |
| `created_at` | `datetime` | Excluded | Forbidden | Required | UTC `TIMESTAMPTZ` (DB default `NOW()`) |

---

### 8.1 Create Transaction

- **Method & URL:** `POST /api/v1/transactions`
- **Description:** Records a new income (`credit`) or expense (`debit`) transaction against an account owned by the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:** None.
- **Query Parameters:** None.
- **Request Body (`TransactionCreate` — see §11 regarding `user_id`):**
  ```json
  {
    "account_id": "11111111-2222-4333-8444-555555555555",
    "statement_id": null,
    "category_id": "22222222-3333-4444-8555-666666666666",
    "amount": "450.75",
    "transaction_type": "debit",
    "merchant": "Blue Tokai Coffee",
    "description": "Morning coffee and snacks",
    "transaction_date": "2026-12-03T09:30:00Z",
    "source": "manual"
  }
  ```
- **Success Status:** `201 Created`
- **Response Body (`TransactionResponse`):**
  ```json
  {
    "id": "33333333-4444-4555-8666-777777777777",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "account_id": "11111111-2222-4333-8444-555555555555",
    "statement_id": null,
    "category_id": "22222222-3333-4444-8555-666666666666",
    "amount": "450.75",
    "transaction_type": "debit",
    "merchant": "Blue Tokai Coffee",
    "description": "Morning coffee and snacks",
    "transaction_date": "2026-12-03T09:30:00Z",
    "source": "manual",
    "created_at": "2026-12-03T10:10:00Z"
  }
  ```
- **Error Responses:** `400 Bad Request` (e.g., category `transaction_type` incompatible with transaction's `debit`/`credit` if enforced), `401 Unauthorized`, `404 Not Found` (referenced `account_id`, `category_id`, or `statement_id` does not exist or is not accessible to the user), `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 8.2 List Transactions

- **Method & URL:** `GET /api/v1/transactions`
- **Description:** Returns a paginated and optionally filtered list of transactions belonging to the authenticated user, ordered deterministically (`transaction_date DESC, created_at DESC`).
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:** None.
- **Query Parameters:**
  - `transaction_type` (`CategoryTransactionType`, optional) — Filter by `debit`, `credit`, or `both`.
  - `page` (`integer`, optional, default `1`, `>= 1`)
  - `page_size` (`integer`, optional, default `20`, `1..100`)
  - `account_id` (`UUID`, optional) — Filter by account
  - `category_id` (`UUID`, optional) — Filter by category
  - `transaction_type` (`TransactionType`: `debit` \| `credit`, optional) — Filter by direction
  - `start_date` (`datetime`, optional) — Inclusive lower bound on `transaction_date`
  - `end_date` (`datetime`, optional) — Inclusive upper bound on `transaction_date`
- **Request Body:** None.
- **Success Status:** `200 OK`
- **Response Body:**
  ```json
  {
    "items": [
      {
        "id": "33333333-4444-4555-8666-777777777777",
        "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
        "account_id": "11111111-2222-4333-8444-555555555555",
        "statement_id": null,
        "category_id": "22222222-3333-4444-8555-666666666666",
        "amount": "450.75",
        "transaction_type": "debit",
        "merchant": "Blue Tokai Coffee",
        "description": "Morning coffee and snacks",
        "transaction_date": "2026-12-03T09:30:00Z",
        "source": "manual",
        "created_at": "2026-12-03T10:10:00Z"
      }
    ],
    "total": 1,
    "page": 1,
    "page_size": 20,
    "total_pages": 1
  }
  ```
- **Error Responses:** `400 Bad Request` (`start_date > end_date`), `401 Unauthorized`, `422 Unprocessable Entity` (invalid UUID, enum, datetime, or pagination bounds), `500 Internal Server Error`.

---

### 8.3 Get Transaction by ID

- **Method & URL:** `GET /api/v1/transactions/{transaction_id}`
- **Description:** Retrieves a specific transaction belonging to the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `transaction_id` (`UUID`, required) — Target transaction ID.
- **Query Parameters:** None.
- **Request Body:** None.
- **Success Status:** `200 OK`
- **Response Body (`TransactionResponse`):**
  ```json
  {
    "id": "33333333-4444-4555-8666-777777777777",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "account_id": "11111111-2222-4333-8444-555555555555",
    "statement_id": null,
    "category_id": "22222222-3333-4444-8555-666666666666",
    "amount": "450.75",
    "transaction_type": "debit",
    "merchant": "Blue Tokai Coffee",
    "description": "Morning coffee and snacks",
    "transaction_date": "2026-12-03T09:30:00Z",
    "source": "manual",
    "created_at": "2026-12-03T10:10:00Z"
  }
  ```
- **Error Responses:** `401 Unauthorized`, `404 Not Found` (not found or owned by another user), `422 Unprocessable Entity`, `500 Internal Server Error`.

---

### 8.4 Update Transaction

- **Method & URL:** `PATCH /api/v1/transactions/{transaction_id}`
- **Description:** Partially updates an existing transaction owned by the authenticated user. Nullable fields (`statement_id`, `category_id`, `merchant`, `description`) can be cleared by explicitly passing `null`, while non-nullable fields reject `null`.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `transaction_id` (`UUID`, required) — Target transaction ID.
- **Query Parameters:** None.
- **Request Body (`TransactionUpdate`):**
  ```json
  {
    "category_id": null,
    "amount": "475.00",
    "description": "Updated coffee receipt"
  }
  ```
- **Success Status:** `200 OK`
- **Response Body (`TransactionResponse`):**
  ```json
  {
    "id": "33333333-4444-4555-8666-777777777777",
    "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
    "account_id": "11111111-2222-4333-8444-555555555555",
    "statement_id": null,
    "category_id": null,
    "amount": "475.00",
    "transaction_type": "debit",
    "merchant": "Blue Tokai Coffee",
    "description": "Updated coffee receipt",
    "transaction_date": "2026-12-03T09:30:00Z",
    "source": "manual",
    "created_at": "2026-12-03T10:10:00Z"
  }
  ```
- **Error Responses:** `401 Unauthorized`, `404 Not Found` (transaction or newly referenced `account_id`/`category_id`/`statement_id` not found or not accessible), `422 Unprocessable Entity` (e.g., `null` on `account_id`/`amount`/`transaction_type`/`transaction_date`/`source`, zero/negative amount, invalid precision, or forbidden immutable fields), `500 Internal Server Error`.

---

### 8.5 Delete Transaction

- **Method & URL:** `DELETE /api/v1/transactions/{transaction_id}`
- **Description:** Deletes a transaction owned by the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:**
  - `transaction_id` (`UUID`, required) — Target transaction ID.
- **Query Parameters:** None.
- **Request Body:** None.
- **Success Status:** `204 No Content`
- **Response Body:** Empty.
- **Error Responses:** `401 Unauthorized`, `404 Not Found`, `422 Unprocessable Entity`, `500 Internal Server Error`.

---

## 9. Pagination and Filtering

### 9.1 Pagination Rules (All List Endpoints)
| Parameter | Type | Default | Constraints | Notes |
|---|---|---|---|---|
| `page` | `integer` | `1` | `>= 1` | 1-based page index |
| `page_size` | `integer` | `20` | `1 <= page_size <= 100` | Maximum 100 records per request |

*Status note:* Pagination query parameter schemas and the paginated response wrapper are documented as part of this API contract and have not yet been implemented in `backend/app/schemas/`.

### 9.2 Supported Transaction Filters (`GET /api/v1/transactions`)
Based on `docs/user-stories.md` (US-16) and the columns in `transactions`:

| Parameter | Type | Behavior |
|---|---|---|
| `account_id` | `UUID` | Exact match on `transactions.account_id` (scoped to authenticated user) |
| `category_id` | `UUID` | Exact match on `transactions.category_id` |
| `transaction_type` | `TransactionType` (`debit` \| `credit`) | Exact match on `transactions.transaction_type` |
| `start_date` | `datetime` | Filters `transaction_date >= start_date` |
| `end_date` | `datetime` | Filters `transaction_date <= end_date` (`400 Bad Request` if `start_date > end_date`) |

**Deterministic Default Ordering:**
- `GET /api/v1/transactions`: `transaction_date DESC, created_at DESC`
- `GET /api/v1/accounts`: `created_at DESC` (or `name ASC` — confirm before implementation)
- `GET /api/v1/categories`: `is_system DESC, name ASC` (confirm before implementation)

### 9.3 Future Filtering & Sorting Enhancements (Not Yet Supported)
The following capabilities are **not** part of the current MVP specification and should be treated as future enhancements if needed:
- Text search on `merchant` or `description` (`q` / `search`)
- Filtering transactions by `source` (`CSV`, `XLSX`, `PDF`, `manual`, `API`) or `statement_id`
- Filtering transactions by amount range (`min_amount`, `max_amount`)
- Filtering accounts by `account_type` or `currency`
- Filtering categories by `transaction_type` or `is_system`
- Client-selectable `sort_by` and `sort_order` parameters

---
## 10. Investment Research API

### 10.1 Overview

The Investment Research module allows authenticated users to store, retrieve, and list investment research records.

The module uses the `investment_research_notes` table and follows user-level data ownership.

**Scope:**
- Create and store investment research records.
- Retrieve a research record by its ID.
- List research records belonging to the authenticated user.
- Filter research records using supported query parameters.

**Out of scope:**
- Live market data retrieval.
- External market/news provider integration.
- AI-generated investment predictions.
- Personalized investment recommendations.
- Updating or deleting existing research records.

### 10.2 Authentication

All Investment Research endpoints require HTTP Bearer authentication.

The authenticated user's UUID must be obtained from the authentication dependency. Clients must never provide or override `user_id`.

### 10.3 Create Investment Research Record

- **Method & URL:** `POST /api/v1/investments/research`
- **Description:** Creates and stores an investment research record for the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).
- **Path Parameters:** None.
- **Query Parameters:** None.

**Request Body (`InvestmentResearchCreate`):**

```json
{
  "ticker_symbol": "RELIANCE",
  "asset_name": "Reliance Industries",
  "asset_class": "equity",
  "sentiment": "bullish",
  "summary": "The research indicates positive business growth prospects.",
  "research_source": [
    {
      "name": "Company Annual Report",
      "url": "https://example.com/annual-report"
    }
  ]
}
```

**Field specifications:**

| Field | Type | Required | Validation |
|---|---|---|---|
| ticker_symbol | string | Yes | 1–30 characters |
| asset_name | string | No | Maximum 150 characters; nullable |
| asset_class | string | Yes | equity, mutual_fund, gold, index |
| sentiment | string | Yes | bullish, neutral, bearish |
| summary | string | Yes | Non-empty text |
| research_source | JSON object/array | No | Nullable JSONB data |

`id`, `user_id`, and `researched_at` are generated or assigned by the server and must not be accepted from the client.

- **Success Status:** `201 Created`

**Response Body (`InvestmentResearchResponse`):**

```json
{
  "id": "33333333-4444-4555-8666-777777777777",
  "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
  "ticker_symbol": "RELIANCE",
  "asset_name": "Reliance Industries",
  "asset_class": "equity",
  "sentiment": "bullish",
  "summary": "The research indicates positive business growth prospects.",
  "research_source": [
    {
      "name": "Company Annual Report",
      "url": "https://example.com/annual-report"
    }
  ],
  "researched_at": "2026-12-12T10:30:00Z"
}
```

**Error Responses:**
- `401 Unauthorized` — Missing or invalid authentication.
- `422 Unprocessable Entity` — Invalid ticker symbol, asset class, sentiment, or request payload.
- `500 Internal Server Error` — Unexpected database or server error.

---

### 10.4 Get Investment Research Record

- **Method & URL:** `GET /api/v1/investments/research/{research_id}`
- **Description:** Retrieves a specific research record owned by the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).

**Path Parameters:**

| Parameter | Type | Description |
|---|---|---|
| research_id | UUID | Unique research record ID |

**Query Parameters:** None.

- **Success Status:** `200 OK`
- **Response Body:** `InvestmentResearchResponse`.

**Error Responses:**
- `401 Unauthorized` — Missing or invalid authentication.
- `404 Not Found` — Record does not exist or does not belong to the authenticated user.
- `500 Internal Server Error` — Unexpected database or server error.

---

### 10.5 List Investment Research Records

- **Method & URL:** `GET /api/v1/investments/research`
- **Description:** Lists investment research records belonging to the authenticated user.
- **Authentication:** Required (`Bearer <access_token>`).

**Query Parameters:**

| Parameter | Type | Default | Description |
|---|---|---|---|
| page | integer | 1 | Page number; minimum 1 |
| page_size | integer | 20 | Records per page; range 1–100 |
| ticker_symbol | string | None | Exact ticker symbol match |
| asset_class | string | None | Filter by supported asset class |
| sentiment | string | None | Filter by sentiment |
| start_date | datetime | None | Filter records researched on or after this timestamp |
| end_date | datetime | None | Filter records researched on or before this timestamp |

If `start_date` is later than `end_date`, the API returns `400 Bad Request`.

**Deterministic Default Ordering:**
- `researched_at DESC`
- `id DESC` as a tie-breaker.

**Success Status:** `200 OK`

**Response Body (`InvestmentResearchListResponse`):**

```json
{
  "items": [
    {
      "id": "33333333-4444-4555-8666-777777777777",
      "user_id": "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee",
      "ticker_symbol": "RELIANCE",
      "asset_name": "Reliance Industries",
      "asset_class": "equity",
      "sentiment": "bullish",
      "summary": "The research indicates positive business growth prospects.",
      "research_source": null,
      "researched_at": "2026-12-12T10:30:00Z"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 20,
  "total_pages": 1
}
```

**Error Responses:**
- `401 Unauthorized` — Missing or invalid authentication.
- `400 Bad Request` — Invalid date range.
- `422 Unprocessable Entity` — Invalid query parameter values.
- `500 Internal Server Error` — Unexpected database or server error.

---

### 10.6 Ownership and Data Integrity Rules

1. Every research record must belong to an authenticated user.
2. The `user_id` must be obtained from the authentication dependency.
3. All retrieval and listing queries must be scoped to the authenticated user's UUID.
4. A user must not be able to retrieve another user's research records.
5. All SQL queries must use parameterized statements.
6. The `research_source` field must be stored and retrieved as PostgreSQL JSONB.
7. The `researched_at` timestamp must be generated by the server/database.
8. Database-generated and immutable fields must not be accepted in request schemas.
9. Research records are read-only after creation in the LM-18 MVP.
10. The module must not generate investment recommendations or guarantee investment returns.

## 10. Ownership and Authorization Rules

1. **Private Resource Isolation (`accounts`, `transactions`):**
   - Every query, update, and delete on `accounts` and `transactions` must include `user_id = <authenticated_user_id>` in the SQL predicate.
   - Accessing, modifying, or deleting a record owned by another user returns **`404 Not Found`** (non-disclosing policy per `docs/financial_planning_contracts.md` §2.1 and `docs/user-stories.md` US-06), preventing enumeration of another user's resource IDs.
2. **Cross-Resource Foreign Key Ownership (`transactions`):**
   - When creating or updating a transaction:
     - `account_id` must exist and belong to the authenticated user.
     - `statement_id` (if non-null) must exist and belong to the authenticated user.
     - `category_id` (if non-null) must exist and be either a shared system category (`is_system = TRUE AND user_id IS NULL`) or a custom category owned by the authenticated user (`user_id = <authenticated_user_id>`).
3. **Shared vs. Custom Category Rules (`transaction_categories`):**
   - **Read (`GET`):** Authenticated users can view both shared system categories (`is_system = TRUE, user_id IS NULL`) and their own custom categories (`is_system = FALSE, user_id = <authenticated_user_id>`). Another user's custom category returns `404 Not Found`.
   - **Write (`POST`, `PATCH`, `DELETE`):** Standard authenticated users can create, update, and delete **only** their own custom categories (`is_system = FALSE`). Attempting to update or delete a shared system category (`is_system = TRUE`) returns **`403 Forbidden`**.
4. **RBAC Enforcement:**
   - `docs/database-design.md` §8 defines `roles`, `permissions`, `user_roles`, and `role_permissions`, and `docs/architecture.md` §7.2 lists example permissions (`account:*`, `transaction:*`, `category:manage`). Role/permission enforcement is not yet implemented in code; until RBAC middleware/dependencies are built, endpoints enforce authenticated identity and record ownership as defined above.

---

## 11. Schema Consistency Notes

Comparison between the LM-05 Pydantic schemas and these API contracts:

1. **`user_id` in `AccountCreate` and `TransactionCreate`:**
   - **Current LM-05 implementation:** `AccountCreate` (`backend/app/modules/accounts/schema.py`) and `TransactionCreate` (`backend/app/modules/transactions/schema.py`) currently define `user_id: UUID` as a required field (mirroring the `NOT NULL` column in `docs/database-design.md`), and both inherit `RequestSchema` (`extra="forbid"`).
   - **API security rule (`docs/user-stories.md` US-08 & `docs/financial_planning_contracts.md` §2.1):** HTTP clients must **not** supply `user_id` to establish ownership; the backend must derive `user_id` from the authenticated token.
   - **Alignment needed when implementing routers:** Either split HTTP request schemas (e.g., `AccountCreateRequest` without `user_id`) from internal service DTOs, or remove `user_id` from `AccountCreate` / `TransactionCreate` and pass `user_id: UUID` as a separate parameter to the service/repository layer (matching `BudgetCreate` and `GoalCreate` in `origin/dev`).
2. **`user_id` and `is_system` in `CategoryCreate`:**
   - **Current LM-05 implementation:** `CategoryCreate` (`backend/app/modules/categories/schema.py`) has `user_id: UUID | None = None` and `is_system: bool = False`.
   - **API contract alignment:** For standard user API requests (`POST /api/v1/categories`), the backend must ignore or disallow client-supplied `user_id` and `is_system=true`, setting `user_id = current_user.id` and `is_system = False` server-side.
3. **Router Prefix & Empty Module Files:**
   - `backend/app/main.py` registers `api_router` at `/api/v1`, while `backend/app/modules/{accounts,categories,transactions}/{router,service,repository,model}.py` are currently empty placeholders.
4. **Monetary Serialization:**
   - LM-05 response schemas type `balance` and `amount` as `Decimal`, which FastAPI/Pydantic v2 serializes to JSON strings (e.g., `"450.75"`), matching the examples in `docs/financial_planning_contracts.md`.

---

## Open Questions / Dependencies

1. **Auth & RBAC Dependencies (Pending):** `backend/app/modules/auth/`, `backend/app/core/security.py`, and `backend/app/core/dependencies.py` are not yet implemented; the exact JWT claims schema and RBAC permission dependency names need confirmation before implementing protected routers.
2. **`Create` Schema Refactoring vs. Request DTOs:** Confirm with the team whether to remove `user_id` (and `is_system` on user category creation) from `AccountCreate`, `CategoryCreate`, and `TransactionCreate` when routers are implemented, or keep separate HTTP request schemas.
3. **Database `ON DELETE` & Uniqueness Rules (LM-03 Pending):** `docs/database-design.md` §11 notes that `ON DELETE` behaviors and unique constraints/indexes are still to be finalized in SQL migrations:
   - Deleting an account with linked `transactions`, `statement_uploads`, or `recurring_transactions` (`409 Conflict` vs. `RESTRICT`).
   - Deleting a category linked to `transactions`, `budgets`, or `recurring_transactions` (`409 Conflict` vs. `SET NULL`).
   - Case-insensitive category name uniqueness (`409 Conflict` per US-15).
4. **Account Balance Consistency Policy:** Confirm whether creating, updating, or deleting a `transaction` automatically recalculates `accounts.balance` in the same database transaction, or whether `accounts.balance` is updated independently (see US-09 distinction between stored vs. calculated balance).
5. **Category `transaction_type` Compatibility Check:** Confirm whether creating/updating a `transaction` must reject a `category_id` whose `transaction_type` (`debit` vs `credit`) conflicts with the transaction's `transaction_type` (similar to `budgets` requiring `debit` or `both` in `financial_planning_contracts.md` §3.1).
6. **Transaction `source` on `POST /transactions` and `PATCH /transactions/{id}`:** Confirm whether public API creation should restrict `source` to `"manual"` / `"API"` (preventing clients from spoofing `"CSV"`/`"XLSX"`/`"PDF"`), and whether `source` and `statement_id` should be immutable on `PATCH`.
7. **Pagination Schema Location:** Confirm whether shared pagination request/response schemas (`PageParams`, `PaginatedResponse[T]`) should be added under `backend/app/schemas/` before router implementation.

---

## 12. Bank Statement Upload & Metadata Contract

Full lifecycle, validation rules, storage design, duplicate-detection requirements, and logging restrictions are documented in [statement-upload-workflow.md](./statement-upload-workflow.md).

### `POST /api/v1/statements/upload`

- **Authentication:** Required (`Bearer` JWT via `get_current_user`; user ID derived strictly from token).
- **Content-Type:** `multipart/form-data`
- **Form Fields:**
  - `file` (required): Single bank statement file in `.csv` (`text/csv`), `.xlsx` (`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`), or `.pdf` (`application/pdf`) format.
  - `account_id` (optional, `UUID`): Associated financial account ID; must exist and belong to the authenticated user (`404 Not Found` otherwise).
- **Success Response (`201 Created`):**

```json
{
  "id": "b7c2f7a0-6e9e-4c9a-9f5b-1c2d3e4f5a6b",
  "account_id": "2c9d9d9a-1111-4444-8888-aaaaaaaaaaaa",
  "file_name": "hdfc_statement_nov.csv",
  "file_type": "CSV",
  "file_size": 2048,
  "upload_status": "VALIDATED",
  "total_transactions": 0,
  "uploaded_at": "2026-12-07T12:30:00Z",
  "message": "Statement file uploaded and validated successfully. Transaction extraction will run in a future processing stage."
}
```

- **Non-Exposed Fields:** `file_path`, internal filesystem paths, extracted financial content, and raw SQL/system exception details are never returned.
- **Error Responses:**
  - `400 Bad Request`: Missing file, unsafe/empty filename, 0-byte upload, or malformed CSV/XLSX/PDF content.
  - `401 Unauthorized`: Missing or invalid Bearer token.
  - `403 Forbidden`: Authenticated user lacks access permission.
  - `404 Not Found`: Supplied `account_id` does not exist or belongs to another user.
  - `413 Content Too Large`: File exceeds `MAX_STATEMENT_FILE_SIZE_BYTES` (default 10 MB).
  - `415 Unsupported Media Type`: Unsupported extension, unsupported/mismatched MIME type, or file signature mismatch.
  - `500 Internal Server Error`: Storage write or database persistence failure (with automatic file rollback cleanup).

### `GET /api/v1/statements`

- **Authentication:** Required (`Bearer` JWT).
- **Query Parameters:** `account_id` (optional `UUID`), `upload_status` (optional `StatementUploadStatus`), `page` (default `1`), `page_size` (default `20`, max `100`).
- **Response (`200 OK`):** Standard `PaginatedResponse[StatementUploadMetadataResponse]` ordered by `uploaded_at DESC, id DESC`, scoped to `user_id = current_user.id` and omitting `file_path`.

### `GET /api/v1/statements/{statement_upload_id}`

- **Authentication:** Required (`Bearer` JWT).
- **Response (`200 OK`):** Single `StatementUploadMetadataResponse` record scoped to `current_user.id` (`404 Not Found` if missing or owned by another user).

### `PATCH /api/v1/statements/{statement_upload_id}/status`

- **Authentication:** Required (`Bearer` JWT).
- **Request Body (`application/json`):** `{"upload_status": "PROCESSING", "total_transactions": 0}` (`total_transactions` optional `>= 0`).
- **Response (`200 OK`):** Updated `StatementUploadMetadataResponse` (`400 Bad Request` on disallowed lifecycle transition; `404 Not Found` if missing or owned by another user).
