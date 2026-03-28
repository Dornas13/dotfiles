"""Turso (libSQL) client wrapper with auto-migration support."""
from __future__ import annotations

import os
from pathlib import Path

import libsql_experimental as libsql  # type: ignore


MIGRATIONS_DIR = Path(__file__).parent / "migrations"
CURRENT_VERSION = 1


def connect() -> libsql.Connection:
    """Return a Turso connection, applying pending migrations on first connect."""
    url = os.environ.get("TURSO_DATABASE_URL", "")
    token = os.environ.get("TURSO_AUTH_TOKEN", "")

    if url:
        conn = libsql.connect(database=url, auth_token=token)
    else:
        # Local fallback for testing / dry-run
        db_path = os.environ.get("LOCAL_DB_PATH", "data/markets.db")
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        conn = libsql.connect(db_path)

    _apply_migrations(conn)
    return conn


def _apply_migrations(conn: libsql.Connection) -> None:
    """Apply any pending SQL migrations in order."""
    conn.execute("BEGIN EXCLUSIVE")
    try:
        # Ensure schema_version table exists
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
        )
        row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
        current = row[0] if row else 0

        for migration_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = int(migration_file.stem.split("_")[0])
            if version <= current:
                continue
            sql = migration_file.read_text()
            # Execute each statement separately (libSQL doesn't support executescript)
            for statement in sql.split(";"):
                stmt = statement.strip()
                if stmt and not stmt.startswith("--"):
                    conn.execute(stmt)

        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise
