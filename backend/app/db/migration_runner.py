
import logging
import re
from pathlib import Path

from app.db.connection import (
    connection_pool,
    open_pool,
    close_pool,
)

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

MIGRATION_PATTERN = re.compile(r"^(\d+)_[a-zA-Z0-9_]+\.sql$")


def get_migration_files() -> list[tuple[str, Path]]:
    """Find and return migration files in version order."""

    migrations = []

    for file_path in MIGRATIONS_DIR.glob("*.sql"):
        match = MIGRATION_PATTERN.match(file_path.name)

        if not match:
            raise ValueError(
                f"Invalid migration filename: {file_path.name}"
            )

        version = match.group(1)
        migrations.append((version, file_path))

    migrations.sort(key=lambda migration: int(migration[0]))

    versions = [version for version, _ in migrations]

    if len(versions) != len(set(versions)):
        raise ValueError("Duplicate migration versions detected.")

    return migrations

def create_migration_table() -> None:
    """Create the migration tracking table if it does not exist."""

    with connection_pool.connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version VARCHAR(50) PRIMARY KEY,
                filename VARCHAR(255) NOT NULL,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
        """)


def get_applied_migrations() -> set[str]:
    """Return the versions of migrations already applied."""

    with connection_pool.connection() as conn:
        rows = conn.execute("""
            SELECT version
            FROM schema_migrations;
        """).fetchall()

    return {row[0] for row in rows}


def apply_migrations() -> None:
    """Apply all pending migrations in version order."""

    create_migration_table()

    applied_migrations = get_applied_migrations()
    migration_files = get_migration_files()

    for version, file_path in migration_files:

        if version in applied_migrations:
            logger.info("Migration %s already applied. Skipping.", version)
            continue

        logger.info("Applying migration: %s", file_path.name)

        migration_sql = file_path.read_text(encoding="utf-8")

        # Execute the migration and record it in one transaction.
        with connection_pool.connection() as conn:
            conn.execute(migration_sql)

            conn.execute(
                """
                INSERT INTO schema_migrations (version, filename)
                VALUES (%s, %s);
                """,
                (version, file_path.name),
            )

        logger.info("Migration %s applied successfully.", version)


def main() -> None:
    """Initialize the connection pool and run migrations."""

    try:
        open_pool()
        apply_migrations()
        logger.info("All migrations completed successfully.")

    finally:
        close_pool()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()