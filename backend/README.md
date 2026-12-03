# LedgerMind Backend Setup

## Prerequisites

- Python >= 3.12
- uv
- PostgreSQL

## Installation

From the backend directory:

    uv sync

## Environment Configuration

Copy the example environment file:

    Copy-Item .env.example .env

Update .env with your local PostgreSQL credentials.

## Verify Configuration

    uv run python -c "from app.core.config import settings; print(settings.app_name)"

## Export Dependencies

    uv export --format requirements.txt --no-hashes --no-emit-project --output-file requirements.txt


## Database Connection

LedgerMind uses PostgreSQL with Psycopg 3 and a synchronous connection pool.

### Configuration

Configure the following environment variables in `.env`:

- DATABASE_HOST
- DATABASE_PORT
- DATABASE_NAME
- DATABASE_USER
- DATABASE_PASSWORD

### Accessing Database Connections

Use the shared connection dependency in FastAPI routes:

```python
from fastapi import Depends
from psycopg import Connection

from app.db.connection import get_db_connection


def example(
    conn: Connection = Depends(get_db_connection)
):
    cursor = conn.execute(
        "SELECT * FROM users WHERE id = %s",
        (1,)
    )
    return cursor.fetchone()
```

Use normal `def` endpoints when directly executing
synchronous database operations. Avoid running blocking
database operations directly inside `async def` endpoints.

Always use parameterized SQL queries.
Never construct queries using string interpolation.

### Testing Database Connectivity

Run:

```powershell
uv run python -m unittest discover -s tests -v
```