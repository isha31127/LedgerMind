import logging

from collections.abc import Generator
from contextlib import ExitStack
from app.db.exceptions import DatabaseConnectionError
from psycopg import Connection
from psycopg_pool import ConnectionPool

from app.core.config import settings


logger = logging.getLogger(__name__)


connection_pool = ConnectionPool(
    conninfo=settings.database_url.get_secret_value(),
    min_size=1,
    max_size=10,
    timeout=10,
    open=False,
)


def open_pool() -> None:
    """Initialize the shared PostgreSQL connection pool."""
    try:
        connection_pool.open(wait=True)

        with connection_pool.connection() as conn:
            conn.execute("SELECT 1")

        logger.info("PostgreSQL connection pool initialized.")

    except Exception as exc:
        logger.error(
            "Failed to initialize PostgreSQL connection pool: %s",
            type(exc).__name__,
        )
        connection_pool.close()
        raise RuntimeError(
            "Unable to initialize PostgreSQL connection pool."
        ) from None


def close_pool() -> None:
    """Close the connection pool."""
    connection_pool.close()
    logger.info("PostgreSQL connection pool closed.")


def get_db_connection() -> Generator[Connection, None, None]:
    """Acquire a connection and safely return it to the pool."""
    with ExitStack() as stack:
        try:
            conn = stack.enter_context(connection_pool.connection())
        except Exception as exc:
            raise DatabaseConnectionError(
                "Unable to acquire database connection."
            ) from exc

        yield conn

def check_database_connection() -> None:
    """Check PostgreSQL connectivity."""
    with connection_pool.connection() as conn:
        conn.execute("SELECT 1")