"""Synthetic application-entry-point regressions for retained database graphs."""
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from backend.main import app
from backend.migrations import CURRENT_VERSION
from backend.tests.client import TestClient


def test_asset_cycle_rejected_and_transfer_remains_restorable():
    with TestClient(app) as client:
        engagement = client.post('/api/engagements', json={'name': 'Synthetic hierarchy'}).json()['id']
        first = client.post(f'/api/engagements/{engagement}/assets', json={
            'name': 'Synthetic root', 'asset_type': 'host',
        }).json()['id']
        second = client.post(f'/api/engagements/{engagement}/assets', json={
            'name': 'Synthetic child', 'asset_type': 'host', 'parent_asset_id': first,
        }).json()['id']
        third = client.post(f'/api/engagements/{engagement}/assets', json={
            'name': 'Synthetic grandchild', 'asset_type': 'host', 'parent_asset_id': second,
        }).json()['id']
        response = client.patch(f'/api/assets/{first}', json={
            'parent_asset_id': third, 'name': 'This synthetic change must not persist',
        })
        assert response.status_code == 422
        root = client.get(f'/api/assets/{first}').json()
        assert root['name'] == 'Synthetic root'
        assert root['parent_asset_id'] is None
        archive = client.get(f'/api/engagements/{engagement}/export')
        assert archive.status_code == 200
        restored = client.post('/api/engagements/import', files={
            'file': ('synthetic.zip', archive.content, 'application/zip'),
        })
        assert restored.status_code == 201, restored.text
        assets = client.get(f'/api/engagements/{restored.json()["id"]}/assets').json()
        assert len(assets) == 3
        assert client.delete(f'/api/engagements/{restored.json()["id"]}').status_code == 204


def test_future_database_refused_before_any_schema_mutation(tmp_path):
    data = tmp_path / 'synthetic-future'
    data.mkdir()
    database = data / 'offsec.db'
    with sqlite3.connect(database) as connection:
        connection.execute('CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT)')
        connection.execute('INSERT INTO schema_migrations VALUES (?, ?)',
                           (CURRENT_VERSION + 1, 'Synthetic future release'))
        connection.execute('CREATE TABLE future_sentinel (content TEXT NOT NULL)')
        connection.execute("INSERT INTO future_sentinel VALUES ('Synthetic retained data')")
        connection.commit()
    before = hashlib.sha256(database.read_bytes()).digest()
    environment = {**os.environ, 'DATA_DIR': str(data), 'SCAN_DIR': str(data / 'scan')}
    command = '''
from fastapi.testclient import TestClient
from backend.main import app
try:
    with TestClient(app):
        raise AssertionError('Unsupported database was accepted')
except RuntimeError as error:
    assert 'downgrade refused' in str(error), str(error)
'''
    result = subprocess.run([sys.executable, '-c', command], env=environment,
                            cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert hashlib.sha256(database.read_bytes()).digest() == before


def test_deleted_asset_subtree_cannot_leak_through_reused_ids():
    from fastapi.testclient import TestClient as AnonymousClient
    from backend.database import engine
    from sqlalchemy import text

    with TestClient(app) as admin:
        first = admin.post('/api/engagements', json={'name': 'Synthetic original scope'}).json()['id']
        second = admin.post('/api/engagements', json={'name': 'Synthetic replacement scope'}).json()['id']
        root = admin.post(f'/api/engagements/{first}/assets', json={
            'name': 'Synthetic deleted root', 'asset_type': 'host',
        }).json()['id']
        child = admin.post(f'/api/engagements/{first}/assets', json={
            'name': 'Synthetic deleted child', 'asset_type': 'host', 'parent_asset_id': root,
        }).json()['id']
        for asset in (root, child):
            assert admin.post(f'/api/chat/asset/{asset}', json=[{
                'role': 'user', 'content': 'SYNTHETIC_PRIVATE_ORIGINAL_CHAT',
            }]).status_code == 201
        credential = admin.post(f'/api/engagements/{first}/credentials', json={
            'username': 'SYNTHETIC_PRIVATE_ORIGINAL_USERNAME', 'secret': 'synthetic-secret',
            'asset_ids': [root, child],
        }).json()['id']
        tool = admin.post(f'/api/engagements/{first}/tool-output', json={
            'tool_name': 'Synthetic fixture', 'content': 'Synthetic retained output', 'asset_id': child,
        }).json()['id']
        assert admin.delete(f'/api/assets/{root}').status_code == 204
        assert admin.get(f'/api/assets/{child}').status_code == 404
        replacements = [admin.post(f'/api/engagements/{second}/assets', json={
            'name': f'Synthetic replacement {number}', 'asset_type': 'host',
        }).json()['id'] for number in range(2)]
        assert replacements == [root, child]  # Exercise SQLite's existing ID-reuse behavior.
        assert admin.get(f'/api/credentials/{credential}').json()['asset_ids'] == []
        assert admin.get(f'/api/tool-output/{tool}').json()['asset_id'] is None
        password = 'Synthetic-replacement-member-password'
        user = admin.post('/api/auth/users', json={
            'username': 'synthetic-replacement-member', 'password': password,
        }).json()['id']
        assert admin.put(f'/api/auth/engagements/{second}/members', json={
            'user_id': user, 'role': 'viewer',
        }).status_code == 200
        with AnonymousClient(app) as member:
            assert member.post('/api/auth/login', json={
                'username': 'synthetic-replacement-member', 'password': password,
            }).status_code == 200
            for asset in replacements:
                assert member.get(f'/api/chat/asset/{asset}').json() == []
                assert member.get(f'/api/assets/{asset}/credentials').json() == []
            assert member.get(f'/api/credentials/{credential}').status_code == 404
        with engine.connect() as connection:
            assert connection.execute(text('PRAGMA foreign_key_check')).fetchall() == []


def test_legacy_orphans_quarantined_on_startup_and_retained_in_recovery(tmp_path):
    data = tmp_path / 'synthetic-orphan-upgrade'
    environment = {**os.environ, 'DATA_DIR': str(data), 'SCAN_DIR': str(data / 'scan')}
    command = r'''
import json
import os
from pathlib import Path
import sqlite3
from sqlalchemy import text
from backend.database import Base, engine
from backend import models

# A synthetic legacy graph with missing assets/engagement, no quarantine table,
# and SQLite FK checking historically disabled. No production fixtures involved.
Base.metadata.create_all(engine)
data = Path(os.environ['DATA_DIR'])
evidence = data / 'uploads' / 'synthetic-original.png'
evidence.parent.mkdir()
evidence.write_bytes(b'SYNTHETIC_ORIGINAL_EVIDENCE')
with engine.begin() as connection:
    connection.execute(text('DROP TABLE retention_quarantine'))
    connection.execute(text('CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT)'))
    connection.execute(text("INSERT INTO schema_migrations VALUES (4, 'Synthetic pre-quarantine version')"))
    connection.execute(text("INSERT INTO engagements(id, name) VALUES (1, 'Synthetic retained engagement')"))
    connection.execute(text("INSERT INTO credentials(id, engagement_id, username, secret) VALUES (1, 1, 'SYNTHETIC_PRIVATE_USERNAME', 'synthetic-secret')"))
    connection.execute(text("INSERT INTO findings(id, engagement_id, title) VALUES (1, 1, 'Synthetic retained finding')"))
    connection.execute(text("INSERT INTO tags(id, name) VALUES (1, 'Synthetic retained tag')"))
    connection.execute(text("INSERT INTO notes(id, asset_id, body) VALUES (1, 1, 'SYNTHETIC_ORPHAN_NOTE')"))
    connection.execute(text('INSERT INTO note_tag VALUES (1, 1)'))
    connection.execute(text('INSERT INTO credential_asset VALUES (1, 1)'))
    connection.execute(text('INSERT INTO finding_asset VALUES (1, 1)'))
    connection.execute(text('INSERT INTO asset_tag VALUES (1, 1)'))
    connection.execute(text("INSERT INTO tool_outputs(id, engagement_id, asset_id, content) VALUES (1, 1, 1, 'SYNTHETIC_RETAINED_TOOL')"))
    connection.execute(models.Screenshot.__table__.insert().values(id=1, engagement_id=1,
        asset_id=1, file_path=str(evidence), filename='synthetic-original.png'))
    connection.execute(text("INSERT INTO chat_messages(context_type, context_id, role, content) VALUES ('asset', 1, 'user', 'SYNTHETIC_ORPHAN_ASSET_CHAT'), ('engagement', 2, 'user', 'SYNTHETIC_ORPHAN_ENGAGEMENT_CHAT')"))

from backend.main import app
from backend.tests.client import TestClient
with TestClient(app) as client:
    engagement = client.post('/api/engagements', json={'name': 'Synthetic new ownership'}).json()['id']
    assert engagement == 2
    asset = client.post(f'/api/engagements/{engagement}/assets', json={'name':'Synthetic reused identifier', 'asset_type':'host'}).json()['id']
    assert asset == 1
    assert client.get(f'/api/chat/asset/{asset}').json() == []
    assert client.get(f'/api/chat/engagement/{engagement}').json() == []
    assert client.get(f'/api/assets/{asset}/credentials').json() == []
    assert client.get(f'/api/assets/{asset}/notes').json() == []
    assert client.get(f'/api/assets/{asset}/findings').json() == []
    assert client.get('/api/tool-output/1').json()['asset_id'] is None
    assert client.get('/api/screenshots/1').json()['asset_id'] is None
    with engine.connect() as connection:
        rows = connection.execute(text('SELECT source_table, record_json FROM retention_quarantine ORDER BY id')).fetchall()
        assert len(rows) == 9, rows
        records = [json.loads(row[1]) for row in rows]
        assert any(row.get('body') == 'SYNTHETIC_ORPHAN_NOTE' for row in records)
        assert any(row.get('content') == 'SYNTHETIC_ORPHAN_ASSET_CHAT' for row in records)
        assert connection.execute(text('PRAGMA foreign_key_check')).fetchall() == []
from backend.migrations import migrate
migrate(engine)
with engine.connect() as connection:
    assert connection.execute(text('SELECT count(*) FROM retention_quarantine')).scalar_one() == 9
assert evidence.read_bytes() == b'SYNTHETIC_ORIGINAL_EVIDENCE'

from backend.recovery import create_backup, restore_backup
archive = data.parent / 'synthetic-private.zip'
restored = data.parent / 'synthetic-restored'
create_backup(data, archive)
restore_backup(archive, restored)
with sqlite3.connect(restored / 'offsec.db') as connection:
    assert connection.execute('SELECT source_table, record_json FROM retention_quarantine ORDER BY id').fetchall() == [tuple(row) for row in rows]
assert (restored / 'uploads' / evidence.name).read_bytes() == evidence.read_bytes()
'''
    result = subprocess.run([sys.executable, '-c', command], env=environment,
                            cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
