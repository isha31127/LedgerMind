import pytest

from app.db.connection import get_db_connection, connection_pool
from app.db.exceptions import DatabaseConnectionError


def test_connection_acquisition_error(monkeypatch):
    def fail_to_acquire():
        raise RuntimeError("Pool unavailable")

    monkeypatch.setattr(connection_pool, "getconn", fail_to_acquire)

    with pytest.raises(DatabaseConnectionError):
        next(get_db_connection())