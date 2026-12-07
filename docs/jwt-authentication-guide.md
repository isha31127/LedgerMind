# JWT Authentication Integration Guide (LM-23)

This guide explains how LedgerMind validates JWT access tokens and how module developers should protect API routes using `Depends(get_current_user)`.

---

## 1. How JWT Authentication Works

1. A user authenticates via `POST /api/v1/auth/login` (LM-22) and receives a signed JWT access token (`token_type: "bearer"`).
2. The token contains:
   - `sub`: Authenticated user's UUID (`str(user.id)`)
   - `iat`: Issued-at UTC timestamp
   - `exp`: Expiration UTC timestamp (`ACCESS_TOKEN_EXPIRE_MINUTES`)
3. For protected requests, the client sends:
   ```http
   Authorization: Bearer <access_token>
   ```
4. `get_current_user` (`backend/app/core/dependencies.py`) handles verification automatically before your route handler executes.

---

## 2. What `get_current_user` Does

`get_current_user` performs the full authentication pipeline:

1. Extracts the Bearer token via `HTTPBearer(auto_error=False)`.
2. Validates the JWT signature, expiration (`exp`), required `sub` claim, and algorithm (`settings.jwt_algorithm`) using `decode_access_token()` in `backend/app/core/security.py`.
3. Parses `sub` as a `UUID`.
4. Queries the `users` table (`AuthRepository.get_user_by_id`) using the pooled Psycopg connection from `get_db_connection`.
5. Returns a `UserResponse` object (`id: UUID`, `full_name: str`, `email: str`, `created_at: datetime`) without exposing `password_hash`.
6. Returns `401 Unauthorized` (`WWW-Authenticate: Bearer`) for any missing, malformed, expired, invalid-signature, missing-`sub`, non-UUID-`sub`, or non-existent user case without leaking JWT secrets or raw exceptions.

*(Schema note: The finalized `users` table in `docs/database-design.md` §2.1 does not currently include an `is_active` column, so all existing `users` rows are treated as active until an `is_active` migration is introduced.)*

---

## 3. Protecting Endpoints in Module Routers

**Advisor, transaction, budget, investment, account, category, and goal routers** should reuse `Depends(get_current_user)` directly instead of implementing their own JWT parsing.

```python
from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import get_current_user
from app.modules.auth.schema import UserResponse

router = APIRouter()


@router.get("/transactions")
def get_transactions(
    current_user: Annotated[UserResponse, Depends(get_current_user)],
):
    return {
        "user_id": str(current_user.id),
    }
```

### Accessing the Authenticated User's UUID
- Access the user's UUID via **`current_user.id`** (`UUID`).
- **Never** trust or accept `user_id` from a request body, path parameter, or query parameter as proof of ownership.

### Scoping Database Queries to the Authenticated User
Always pass `current_user.id` into your service and SQL `WHERE` clauses:

```python
# Example raw Psycopg query scoped to the authenticated user
cur.execute(
    """
    SELECT id, account_id, amount, transaction_type, transaction_date
    FROM transactions
    WHERE user_id = %s
    ORDER BY transaction_date DESC
    """,
    (current_user.id,),
)
```

For single-record reads, updates, and deletes, always include `AND user_id = %s` (returning `404 Not Found` if no matching row exists for that user).
