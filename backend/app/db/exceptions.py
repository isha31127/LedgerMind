class DatabaseError(Exception):
    """Base exception for database operations."""


class DatabaseConnectionError(DatabaseError):
    """Raised when a database connection cannot be acquired."""


class DatabaseQueryError(DatabaseError):
    """Raised when a database query fails."""


class DatabaseTransactionError(DatabaseError):
    """Raised when a database transaction fails."""