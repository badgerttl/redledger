"""Idempotent, additive schema upgrades with an explicit applied-version ledger."""
from sqlalchemy import text
from backend.database import ensure_sqlite_schema
from backend.security import migrate_credentials

CURRENT_VERSION = 11


def preflight(engine):
    """Refuse unsupported versions before create_all can alter an existing DB."""
    with engine.connect() as connection:
        ledger = connection.execute(text(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
        )).first()
        if ledger is None:
            return
        versions = connection.execute(text("SELECT version FROM schema_migrations")).scalars()
        if any(version > CURRENT_VERSION for version in versions):
            raise RuntimeError("Database was upgraded by a newer RedLedger release; downgrade refused")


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

    with engine.begin() as connection:
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(findings)"))}
        for name, default in {
            "remediation_owner": "", "due_date": "", "ticket_reference": "", "disposition": "open",
            "retest_date": "", "retest_result": "pending", "verification_notes": "", "verification_evidence_json": "[]",
        }.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE findings ADD COLUMN {name} TEXT NOT NULL DEFAULT '{default}'"))
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (3, 'remediation lifecycle and retained history')"))
    with engine.begin() as connection:
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(screenshots)"))}
        for name, definition in {
            "engagement_id": "INTEGER REFERENCES engagements(id)",
            "captured_at": "TEXT NOT NULL DEFAULT ''",
            "sha256": "TEXT NOT NULL DEFAULT ''",
            "original_id": "INTEGER REFERENCES screenshots(id)",
            "redaction_note": "TEXT NOT NULL DEFAULT ''",
            "archived": "BOOLEAN NOT NULL DEFAULT 0",
        }.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE screenshots ADD COLUMN {name} {definition}"))
    from backend.routers.screenshots import migrate_evidence
    migrate_evidence(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (4, 'evidence ownership integrity and retained derivatives')"))
    from backend.retention import quarantine_orphan_references
    quarantine_orphan_references(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (5, 'quarantine legacy orphan references without discarding data')"))

    from backend.models import SemgrepScan
    SemgrepScan.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as connection:
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (6, 'durable local Semgrep scan history')"))

    with engine.begin() as connection:
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(semgrep_scans)"))}
        for name, definition in {"rule_count": "INTEGER", "rules_run": "INTEGER", "coverage_json": "TEXT NOT NULL DEFAULT ''", "profile": "TEXT NOT NULL DEFAULT 'bundled'", "settings_json": "TEXT NOT NULL DEFAULT ''"}.items():
            if name not in columns:
                connection.execute(text(f"ALTER TABLE semgrep_scans ADD COLUMN {name} {definition}"))
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (7, 'record Semgrep profiles settings coverage and bounded skip diagnostics')"))

    with engine.begin() as connection:
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(semgrep_results)"))}
        if "remediation_json" not in columns:
            connection.execute(text("ALTER TABLE semgrep_results ADD COLUMN remediation_json TEXT NOT NULL DEFAULT '[]'"))
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (8, 'retain remediation conversations with individual review results')"))

    # Additive upgrade: preserve original message IDs, content, timestamps and legacy API access.
    from backend.models import ChatThread
    from uuid import uuid4
    ChatThread.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as connection:
        columns = {row[1] for row in connection.execute(text("PRAGMA table_info(chat_messages)"))}
        if "thread_id" not in columns:
            connection.execute(text("ALTER TABLE chat_messages ADD COLUMN thread_id TEXT REFERENCES chat_threads(id) ON DELETE CASCADE"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_thread_id ON chat_messages(thread_id)"))
        contexts = connection.execute(text("SELECT DISTINCT context_type, context_id FROM chat_messages WHERE thread_id IS NULL")).all()
        for context_type, context_id in contexts:
            thread_id = connection.execute(text("SELECT id FROM chat_threads WHERE context_type=:kind AND context_id=:context AND is_legacy=1"),
                                           {"kind": context_type, "context": context_id}).scalar()
            if thread_id is None:
                thread_id = str(uuid4())
                connection.execute(text("""INSERT INTO chat_threads(id,context_type,context_id,title,is_legacy,created_at,updated_at)
                    VALUES(:id,:kind,:context,'Previous conversation',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"""),
                    {"id": thread_id, "kind": context_type, "context": context_id})
            connection.execute(text("UPDATE chat_messages SET thread_id=:id WHERE context_type=:kind AND context_id=:context AND thread_id IS NULL"),
                               {"id": thread_id, "kind": context_type, "context": context_id})
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (9, 'independent chat conversations with retained legacy history')"))

    from backend.models import ChatRun
    ChatRun.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as connection:
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (10, 'durable independent assistant generation runs')"))

    from backend.models import ChatThreadRead
    ChatThreadRead.__table__.create(bind=engine, checkfirst=True)
    with engine.begin() as connection:
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_runs_assistant_message_id ON chat_runs(assistant_message_id)"))
        connection.execute(text("INSERT OR IGNORE INTO schema_migrations(version, name) VALUES (11, 'per-account assistant reply read positions')"))
