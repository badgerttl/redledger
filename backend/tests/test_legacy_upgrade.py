"""Upgrade an actual pre-hardening schema through application startup, twice."""
import base64
import hashlib
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

SCHEMA = Path(__file__).parent / 'fixtures/pre_hardening_schema.sql'
ROOT = Path(__file__).resolve().parents[2]


def test_pre_hardening_schema_retains_records_files_and_ids(tmp_path):
    data = tmp_path / 'legacy-synthetic'
    uploads = data / 'uploads'; uploads.mkdir(parents=True)
    reports = data / 'reports'; reports.mkdir()
    image = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAACgAAAAeCAIAAADRv8uKAAAAKklEQVR4nO3NMQEAAAgDILV/51nBzwcK0Enqw7ysYrFYLBaLxWKxWCw+WROiAzmaldhuAAAAAElFTkSuQmCC')
    evidence = uploads / 'legacy-synthetic.png'; evidence.write_bytes(image)
    report = reports / 'engagement_101_report.md'; report.write_text('Synthetic retained legacy report\n')
    db = sqlite3.connect(data / 'offsec.db')
    db.executescript(SCHEMA.read_text())
    db.execute("INSERT INTO engagements(id,name,description,status,client_name,created_at) VALUES(101,'Synthetic legacy engagement','Retain original description','active','Synthetic client','2025-01-01 12:00:00')")
    db.execute("INSERT INTO assets(id,engagement_id,name,asset_type,target) VALUES(201,101,'Synthetic legacy asset','host','synthetic.invalid')")
    db.execute("INSERT INTO findings(id,engagement_id,title,description,impact,remediation,severity,status) VALUES(301,101,'Synthetic legacy finding','Original details','Original impact','Original remediation','High','confirmed')")
    db.execute('INSERT INTO finding_asset(finding_id,asset_id) VALUES(301,201)')
    db.execute("INSERT INTO credentials(id,engagement_id,username,secret,secret_type,source,status) VALUES(401,101,'synthetic-account','SYNTHETIC_LEGACY_SECRET','plaintext','Synthetic source','confirmed')")
    db.execute('INSERT INTO credential_asset(credential_id,asset_id) VALUES(401,201)')
    db.execute("INSERT INTO engagement_notes(id,engagement_id,body) VALUES(501,101,'Synthetic engagement note')")
    db.execute("INSERT INTO finding_notes(id,finding_id,body) VALUES(502,301,'Synthetic finding note')")
    db.execute("INSERT INTO notes(id,asset_id,body) VALUES(503,201,'Synthetic asset note')")
    db.execute("INSERT INTO chat_messages(id,context_type,context_id,role,content) VALUES(601,'engagement',101,'user','Synthetic retained chat')")
    db.execute("INSERT INTO screenshots(id,finding_id,file_path,filename,caption,created_at) VALUES(701,301,?,'legacy-synthetic.png','Synthetic legacy evidence','2025-01-02 03:04:05')", (str(evidence),))
    db.execute("INSERT INTO settings(key,value) VALUES('synthetic-custom-setting','Retained customization')")
    db.execute('CREATE TABLE synthetic_extension(id INTEGER PRIMARY KEY, value TEXT NOT NULL)')
    db.execute("INSERT INTO synthetic_extension VALUES(801,'Retained extension data')")
    db.commit()
    tables = [row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    columns = {table: [row[1] for row in db.execute(f'PRAGMA table_info("{table}")')] for table in tables}
    original = {table: db.execute(f'SELECT * FROM "{table}" ORDER BY rowid').fetchall() for table in tables}
    db.close()
    env = {key: value for key, value in os.environ.items() if not key.startswith('REDLEDGER_') and key not in {'DATA_DIR', 'SCAN_DIR', 'LLM_PROXY_URL'}}
    env.update(DATA_DIR=str(data), SCAN_DIR=str(data / 'scan'), REDLEDGER_ADMIN_PASSWORD='Synthetic-upgrade-password-2026', REDLEDGER_AI_ENABLED='false')
    child = '''
from backend.main import app
from backend.tests.client import TestClient
from backend.database import engine
from backend.migrations import CURRENT_VERSION
from sqlalchemy import text
import hashlib
revision = None
for attempt in range(2):
    with TestClient(app) as client:
        assert client.get('/api/health').status_code == 200
        assert client.get('/api/engagements/101').json()['name'] == 'Synthetic legacy engagement'
        finding = client.get('/api/findings/301').json()
        assert finding['title'] == 'Synthetic legacy finding'
        assert finding['remediation_owner'] == '' and finding['retest_result'] == 'pending'
        assert finding['affected_assets'][0]['id'] == 201
        assert client.get('/api/engagements/101/notes').json()[0]['body'] == 'Synthetic engagement note'
        assert client.get('/api/findings/301/notes').json()[0]['body'] == 'Synthetic finding note'
        assert client.get('/api/chat/engagement/101').json()[0]['content'] == 'Synthetic retained chat'
        threads = client.get('/api/chat/engagement/101/threads').json()
        assert len(threads) == 1 and threads[0]['is_legacy']
        assert threads[0]['title'] == 'Previous conversation'
        assert client.get('/api/chat/engagement/101/threads/' + threads[0]['id'] + '/messages').json()[0]['id'] == 601
        credential = client.get('/api/credentials/401')
        assert 'SYNTHETIC_LEGACY_SECRET' not in credential.text
        assert client.post('/api/credentials/401/reveal').json()['secret'] == 'SYNTHETIC_LEGACY_SECRET'
        evidence = client.get('/api/screenshots/701').json()
        assert evidence['engagement_id'] == 101 and evidence['integrity'] == 'verified'
        assert evidence['sha256'] == hashlib.sha256(client.get('/api/screenshots/701/file').content).hexdigest()
        root = '/api/engagements/101/report'
        if attempt == 0:
            assert client.get(root + '/download?format=md').text == 'Synthetic retained legacy report\\n'
            response = client.post(root, json={})
            assert response.status_code == 200, response.text
            revision = response.json()['revision_id']
        assert 'Synthetic legacy finding' in client.get(root + '/preview', params={'revision_id': revision}).text
        with engine.connect() as connection:
            assert list(connection.execute(text('SELECT version FROM schema_migrations ORDER BY version')).scalars()) == list(range(1, CURRENT_VERSION + 1))
'''
    result = subprocess.run([sys.executable, '-c', child], cwd=ROOT, env=env, capture_output=True, text=True, timeout=90)
    assert result.returncode == 0, result.stdout + result.stderr
    assert evidence.read_bytes() == image
    assert report.read_text() == 'Synthetic retained legacy report\n'
    with sqlite3.connect(data / 'offsec.db') as upgraded:
        for table in tables:
            projection = ','.join('"' + column + '"' for column in columns[table])
            rows = upgraded.execute(f'SELECT {projection} FROM "{table}" ORDER BY rowid').fetchall()
            if table == 'credentials':
                index = columns[table].index('secret')
                assert rows[0][index].startswith('fernet:v1:')
                rows = [tuple('SYNTHETIC_LEGACY_SECRET' if i == index else value for i, value in enumerate(row)) for row in rows]
            assert rows == original[table], table
        assert upgraded.execute('PRAGMA integrity_check').fetchone() == ('ok',)
        assert not upgraded.execute('PRAGMA foreign_key_check').fetchall()
