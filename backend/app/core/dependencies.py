"""Shared application dependencies."""

from app.db.connection import get_db_connection

__all__ = ["get_db_connection"]
