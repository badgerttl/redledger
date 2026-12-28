"""Preserve legacy orphan records privately before removing ambiguous live links.

Never infer an engagement for a missing entity. Quarantine records remain in the
database and complete recovery archives, with their original keys/content.
"""
import base64
from datetime import datetime, timezone
import json
import logging

from sqlalchemy import text


def _json(value):
    def encode(item):
        if isinstance(item, bytes):
            return {"encoding": "base64", "value": base64.b64encode(item).decode()}
        raise TypeError("Unsupported quarantine value")
    return json.dumps(value, sort_keys=True, default=encode)


def quarantine_orphan_references(engine):
    """Idempotent, transactional cleanup; no files or recoverable content lost."""
    quarantined = 0
    with engine.begin() as connection:
        def preserve(table, row, keys, reason):
            nonlocal quarantined
            connection.execute(text("""INSERT INTO retention_quarantine
                (source_table, source_key, record_json, reason, created_at)
                VALUES (:table, :key, :record, :reason, :created)"""), {
                'table': table, 'key': _json({key: row[key] for key in keys}),
                'record': _json(dict(row)), 'reason': reason,
                'created': datetime.now(timezone.utc).isoformat(),
            })
            quarantined += 1

        def process(table, predicate, keys, *, detach=None, reason, parameters=None):
            # Table/column identifiers originate only from the fixed inventory below.
            rows = connection.execute(text(f'SELECT * FROM "{table}" WHERE {predicate}'), parameters or {}).mappings().all()
            for row in rows:
                preserve(table, row, keys, reason)
                where = ' AND '.join(f'"{key}" = :{key}' for key in keys)
                operation = f'UPDATE "{table}" SET "{detach}" = NULL' if detach else f'DELETE FROM "{table}"'
                connection.execute(text(f'{operation} WHERE {where}'), {key: row[key] for key in keys})

        tables = {row[0] for row in connection.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))}
        message_columns = {row[1] for row in connection.execute(text('PRAGMA table_info(chat_messages)'))}
        if 'chat_runs' in tables and 'thread_id' in message_columns:
            process('chat_runs',
                    "NOT EXISTS (SELECT 1 FROM chat_threads t WHERE t.id=chat_runs.thread_id AND t.context_type='engagement' AND t.context_id=chat_runs.engagement_id) OR NOT EXISTS (SELECT 1 FROM engagements e WHERE e.id=chat_runs.engagement_id) OR NOT EXISTS (SELECT 1 FROM chat_messages m WHERE m.id=chat_runs.user_message_id AND m.thread_id=chat_runs.thread_id) OR NOT EXISTS (SELECT 1 FROM chat_messages m WHERE m.id=chat_runs.assistant_message_id AND m.thread_id=chat_runs.thread_id)",
                    ['id'], reason='Chat run references are missing or inconsistent; retained privately')

        for context, target in (('asset', 'assets'), ('engagement', 'engagements')):
            process('chat_messages',
                    f'context_type = :context AND NOT EXISTS (SELECT 1 FROM {target} WHERE {target}.id = chat_messages.context_id)',
                    ['id'], parameters={'context': context},
                    reason=f'Referenced {context} is missing; original chat ownership cannot be inferred')
            process('chat_threads',
                    f'context_type = :context AND NOT EXISTS (SELECT 1 FROM {target} WHERE {target}.id = chat_threads.context_id)',
                    ['id'], parameters={'context': context},
                    reason=f'Referenced {context} is missing; original conversation ownership cannot be inferred')

        if 'chat_thread_reads' in tables:
            process('chat_thread_reads',
                    "NOT EXISTS (SELECT 1 FROM chat_threads t WHERE t.id=chat_thread_reads.thread_id) OR NOT EXISTS (SELECT 1 FROM auth_users u WHERE u.id=chat_thread_reads.user_id)",
                    ['user_id', 'thread_id'], reason='Personal chat read position has no account or conversation; retained privately')

        for table, keys in (
            ('credential_asset', ['credential_id', 'asset_id']),
            ('finding_asset', ['finding_id', 'asset_id']),
            ('asset_tag', ['asset_id', 'tag_id']),
        ):
            process(table, f'NOT EXISTS (SELECT 1 FROM assets WHERE assets.id = {table}.asset_id)', keys,
                    reason='Referenced asset is missing; association quarantined before ID reuse')

        orphan_notes = 'SELECT id FROM notes WHERE NOT EXISTS (SELECT 1 FROM assets WHERE assets.id = notes.asset_id)'
        process('note_tag', f'note_id IN ({orphan_notes}) OR NOT EXISTS (SELECT 1 FROM notes WHERE notes.id = note_tag.note_id)',
                ['note_id', 'tag_id'], reason='Referenced note is missing or its asset ownership is unknown')
        process('notes', 'NOT EXISTS (SELECT 1 FROM assets WHERE assets.id = notes.asset_id)', ['id'],
                reason='Referenced asset is missing; original note ownership cannot be inferred')

        for table, column in (('tool_outputs', 'asset_id'), ('screenshots', 'asset_id'), ('assets', 'parent_asset_id')):
            process(table,
                    f'{column} IS NOT NULL AND NOT EXISTS (SELECT 1 FROM assets AS owner WHERE owner.id = {table}.{column})',
                    ['id'], detach=column,
                    reason='Referenced asset is missing; original record retained and ambiguous reference detached')
    if quarantined:
        logging.getLogger(__name__).warning(
            "Preserved %d legacy orphan records in private retention quarantine; consult docs/RECOVERY.md",
            quarantined,
        )
    return quarantined
