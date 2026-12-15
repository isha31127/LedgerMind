import logging

from collections.abc import Generator
from contextlib import ExitStack
import time

from psycopg import Connection
from psycopg_pool import ConnectionPool

from app.core.config import settings
from app.db.exceptions import DatabaseConnectionError
from app.observability.metrics import (
    record_database_error,
    record_db_query,
    register_db_pool_stats_provider,
)
from app.observability.tracing import start_span


logger = logging.getLogger(__name__)


connection_pool = ConnectionPool(
    conninfo=settings.database_url.get_secret_value(),
    min_size=1,
    max_size=10,
    timeout=10,
    open=False,
)


def _get_pool_stats() -> dict[str, int]:
    """Return active, idle, and max connection counts without opening new connections."""
    stats = connection_pool.get_stats()
    max_conns = int(stats.get("pool_max", getattr(connection_pool, "max_size", 0)))
    if getattr(connection_pool, "closed", False):
        return {"active": 0, "idle": 0, "max": max_conns}
    idle = int(stats.get("pool_available", 0))
    pool_size = int(stats.get("pool_size", 0))
    active = max(0, pool_size - idle)
    return {"active": active, "idle": idle, "max": max_conns}


register_db_pool_stats_provider(_get_pool_stats)


def open_pool() -> None:
    """Initialize the shared PostgreSQL connection pool."""
    try:
        connection_pool.open(wait=True)

        with connection_pool.connection() as conn:
            conn.execute("SELECT 1")

        logger.info("PostgreSQL connection pool initialized.")

    except Exception as exc:
        record_database_error("pool_open")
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
            record_database_error("connection_acquire")
            raise DatabaseConnectionError(
                "Unable to acquire database connection."
            ) from exc

        yield conn

def check_database_connection() -> None:
    """Check PostgreSQL connectivity."""
    started = time.perf_counter()
    try:
        with start_span("db.health_check", component="database", only_if_active=True):
            with connection_pool.connection() as conn:
                conn.execute("SELECT 1")
    except Exception:
        record_database_error("health_check")
        raise
    finally:
        record_db_query("health_check", time.perf_counter() - started)