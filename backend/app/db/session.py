from collections.abc import Generator
from contextlib import contextmanager

from psycopg import Connection

from app.db.exceptions import DatabaseTransactionError


@contextmanager
def transaction(conn: Connection) -> Generator[Connection, None, None]:
    """Commit successful operations and roll back failed operations."""
    try:
        with conn.transaction():
            yield conn

    except DatabaseTransactionError:
        raise

    except Exception as exc:
        raise DatabaseTransactionError(
            "Database transaction failed."
        ) from exc