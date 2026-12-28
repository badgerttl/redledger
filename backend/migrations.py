"""Idempotent, additive schema upgrades with an explicit applied-version ledger."""
from sqlalchemy import text
from backend.database import ensure_sqlite_schema
from backend.security import migrate_credentials

CURRENT_VERSION = 2


def migrate(engine):
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"))
        versions = set(connection.execute(text("SELECT version FROM schema_migrations")).scalars())
        if any(version > CURRENT_VERSION for version in versions):
            raise RuntimeError("Database was upgraded by a newer RedLedger release; downgrade refused")
    ensure_sqlite_schema()
    with engine.begin() as connection:
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (1, 'legacy additive columns and revision/auth tables')"))
    migrate_credentials(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (2, 'credential encryption with retained recovery key')"))
