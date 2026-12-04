# LedgerMind – Database Usage Guide

## 1. Overview

LedgerMind uses PostgreSQL with Psycopg 3 for database operations.

All database access should use the shared utilities in `app/db/`.

- No ORM is used.
- SQL queries must be parameterized.
- Connections are acquired through the shared connection pool.
- Multi-query operations should use transactions.
- Query results are returned as dictionaries where applicable.

## 2. Database Connection Dependency

Import the shared FastAPI dependency:

```python
from fastapi import Depends
from psycopg import Connection

from app.core.dependencies import get_db_connection


@router.get("/example")
def get_example(conn: Connection = Depends(get_db_connection)):
    ...
```

The connection is automatically returned to the pool after the request completes.

## 3. Query Execution

Import the shared query functions:

```python
from app.db.queries import (
    fetch_one,
    fetch_all,
    execute,
    execute_returning,
)
```

### Fetch one record

```python
user = fetch_one(
    conn,
    "SELECT * FROM users WHERE id = %s",
    (user_id,),
)
```

Returns a dictionary or `None`.

### Fetch multiple records

```python
users = fetch_all(
    conn,
    "SELECT * FROM users WHERE is_active = %s",
    (True,),
)
```

Returns a list of dictionaries.

### Execute INSERT, UPDATE or DELETE

```python
affected_rows = execute(
    conn,
    "UPDATE users SET is_active = %s WHERE id = %s",
    (False, user_id),
)
```

Returns the affected row count.

### Execute with RETURNING

```python
user = execute_returning(
    conn,
    """
    INSERT INTO users (email, full_name)
    VALUES (%s, %s)
    RETURNING id, email, full_name
    """,
    (email, full_name),
)
```

Returns the resulting dictionary or `None`.

## 4. Parameterized SQL

Always pass values separately from SQL statements.

Correct:

```python
fetch_one(
    conn,
    "SELECT * FROM users WHERE email = %s",
    (email,),
)
```

Incorrect:

```python
query = f"SELECT * FROM users WHERE email = '{email}'"
```

Never interpolate user-provided values directly into SQL.

## 5. Transaction Management

Import:

```python
from app.db.session import transaction
```

Use a transaction when multiple database operations must succeed or fail together.

Example: recording a goal contribution and updating its balance.

```python
with transaction(conn):
    execute(
        conn,
        """
        INSERT INTO goal_contributions (goal_id, amount)
        VALUES (%s, %s)
        """,
        (goal_id, amount),
    )

    execute(
        conn,
        """
        UPDATE goals
        SET current_amount = current_amount + %s
        WHERE id = %s
        """,
        (amount, goal_id),
    )
```

- Successful operations are committed.
- Exceptions trigger rollback.
- Transaction failures are exposed as `DatabaseTransactionError`.

Do not manually commit individual queries inside this transaction block.

## 6. Database Exceptions

Import shared exceptions from:

```python
from app.db.exceptions import (
    DatabaseError,
    DatabaseConnectionError,
    DatabaseQueryError,
    DatabaseTransactionError,
)
```

These provide a consistent exception hierarchy for database operations.

## 7. Testing

Integration tests use the dedicated Neon test database configured through `TEST_DATABASE_URL`.

Run the test suite:

```powershell
uv run pytest
```

Run database utility tests only:

```powershell
uv run pytest tests/test_db_utilities.py tests/test_db_connection_errors.py -v
```

Never point integration tests at a shared or production database.

## 8. Development Rules

1. Use the shared connection dependency.
2. Use shared query execution functions.
3. Parameterize all SQL values.
4. Use transactions for related multi-query operations.
5. Do not introduce an ORM.
6. Coordinate schema changes through the migration process.
7. Never commit database credentials or `.env` files.
