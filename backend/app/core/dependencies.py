
from psycopg_pool import ConnectionPool

from app.db.connection import connection_pool


def get_db_pool() -> ConnectionPool:
    """Return the shared database connection pool."""
    return connection_pool


__all__ = ["get_db_connection", "get_current_user", "get_db_pool"]
