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

### Environment Configuration

Configure the database connection string in your `.env` file:

```env
DATABASE_URL="postgresql://username:password@host/database?sslmode=require"
```

For team development, use the authorized Neon development branch connection string.

Never commit `.env` or expose database credentials in GitHub.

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

Use normal `def` endpoints when directly executing synchronous database operations. Avoid running blocking database operations directly inside `async def` endpoints.

Always use parameterized SQL queries. Never construct queries using string interpolation.

## Database Migrations

LedgerMind uses versioned SQL migration files with Psycopg. No ORM-based migration tool is used.

Migration files are maintained in:

```text
app/db/migrations/
├── 001_initial_schema.sql
└── 002_add_indexes.sql
```

### Running Migrations

From the backend directory, execute:

```powershell
uv run python -m app.db.migration_runner
```

The migration runner:

1. Creates the `schema_migrations` tracking table if it does not exist.
2. Discovers SQL migration files.
3. Executes pending migrations in version order.
4. Records successfully applied migrations.
5. Skips migrations that have already been applied.

Each migration and its tracking record are committed in the same transaction.

### Adding New Migrations

For future database changes, create a new numbered SQL file:

```text
003_add_new_feature.sql
004_update_existing_table.sql
```

Never modify a migration that has already been applied to a shared database. Create a new migration instead.

### Team Database Setup

1. Clone or pull the latest repository.
2. Install dependencies using `uv sync`.
3. Configure your authorized Neon development connection string in `.env`.
4. Run the migration command.
5. Start the backend application.

All team members should use the shared development database and coordinate schema changes through migration files.