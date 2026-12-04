
import pytest
from psycopg_pool import ConnectionPool

from app.core.config import settings
from app.db.exceptions import (
    DatabaseQueryError,
    DatabaseTransactionError,
)
from app.db.queries import (
    execute,
    execute_returning,
    fetch_all,
    fetch_one,
)
from app.db.session import transaction


@pytest.fixture(scope="module")
def test_pool():
    """Create an isolated pool for PostgreSQL integration tests."""
    if settings.test_database_url is None:
        pytest.fail("TEST_DATABASE_URL must be configured for integration tests.")

    pool = ConnectionPool(
        conninfo=settings.test_database_url.get_secret_value(),
        min_size=1,
        max_size=1,
        open=False,
    )

    pool.open(wait=True)

    try:
        yield pool
    finally:
        pool.close()


@pytest.fixture
def db_connection(test_pool):
    """Provide a test connection and a temporary table."""
    with test_pool.connection() as conn:
        conn.execute("""
            CREATE TEMP TABLE IF NOT EXISTS lm_test_records (
                id SERIAL PRIMARY KEY,
                name TEXT NOT NULL,
                amount INTEGER NOT NULL
            )
        """)
        conn.execute("TRUNCATE TABLE lm_test_records RESTART IDENTITY")
        conn.commit()

        yield conn


def test_fetch_one(db_connection):
    execute(
        db_connection,
        "INSERT INTO lm_test_records (name, amount) VALUES (%s, %s)",
        ("Samuel", 100),
    )
    db_connection.commit()

    result = fetch_one(
        db_connection,
        "SELECT * FROM lm_test_records WHERE name = %s",
        ("Samuel",),
    )

    assert result is not None
    assert result["name"] == "Samuel"
    assert result["amount"] == 100


def test_fetch_all(db_connection):
    execute(
        db_connection,
        "INSERT INTO lm_test_records (name, amount) VALUES (%s, %s)",
        ("Alice", 100),
    )
    execute(
        db_connection,
        "INSERT INTO lm_test_records (name, amount) VALUES (%s, %s)",
        ("Bob", 200),
    )
    db_connection.commit()

    results = fetch_all(
        db_connection,
        "SELECT * FROM lm_test_records ORDER BY id",
    )

    assert len(results) == 2
    assert results[0]["name"] == "Alice"
    assert results[1]["name"] == "Bob"


def test_execute_returning(db_connection):
    result = execute_returning(
        db_connection,
        """
        INSERT INTO lm_test_records (name, amount)
        VALUES (%s, %s)
        RETURNING id, name, amount
        """,
        ("Charlie", 300),
    )
    db_connection.commit()

    assert result is not None
    assert result["id"] is not None
    assert result["name"] == "Charlie"


def test_transaction_commit(db_connection):
    with transaction(db_connection):
        execute(
            db_connection,
            "INSERT INTO lm_test_records (name, amount) VALUES (%s, %s)",
            ("Commit Test", 500),
        )

    result = fetch_one(
        db_connection,
        "SELECT * FROM lm_test_records WHERE name = %s",
        ("Commit Test",),
    )

    assert result is not None


def test_transaction_rollback(db_connection):
    with pytest.raises(DatabaseTransactionError):
        with transaction(db_connection):
            execute(
                db_connection,
                "INSERT INTO lm_test_records (name, amount) VALUES (%s, %s)",
                ("Rollback Test", 600),
            )
            raise ValueError("Simulated failure")

    result = fetch_one(
        db_connection,
        "SELECT * FROM lm_test_records WHERE name = %s",
        ("Rollback Test",),
    )

    assert result is None


def test_query_error_handling(db_connection):
    with pytest.raises(DatabaseQueryError):
        fetch_one(db_connection, "SELECT * FROM nonexistent_table")


def test_connection_reusable_after_rollback(db_connection):
    with pytest.raises(DatabaseTransactionError):
        with transaction(db_connection):
            raise ValueError("Simulated transaction failure")

    result = fetch_one(db_connection, "SELECT 1 AS value")

    assert result == {"value": 1}
