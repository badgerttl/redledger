import os
from backend.tests.client import TestClient
from backend.main import app
from backend.database import SessionLocal
from backend.models import Engagement, Finding

def test_private_recovery_cli_roundtrip_and_integrity(tmp_path):
    import subprocess
    import sys
    import json
    import zipfile
    import sqlite3
    import io
    import uuid
    from PIL import Image
    from fastapi.testclient import TestClient as AnonymousClient
    from backend.models import EngagementNote, FindingNote, ChatMessage, Setting, FindingHistory, SemgrepScan, ChatRun, ChatThreadRead
    with TestClient(app) as client:
        with SessionLocal() as db:
            eng = Engagement(name="Synthetic recovery fixture")
            db.add(eng)
            db.flush()
            finding = Finding(engagement_id=eng.id, title="Synthetic retention", remediation_owner="Synthetic recovery owner", due_date="2027-01-14", retest_result="passed")
            db.add(finding)
            db.flush()
            db.add_all([SemgrepScan(engagement_id=eng.id, repository="synthetic-recovery-repo", status="completed", source_sha256="a" * 64), FindingHistory(finding_id=finding.id, changes_json='{"status":{"before":"reported","after":"remediated"}}'), EngagementNote(engagement_id=eng.id, body="Synthetic engagement note"),
                        FindingNote(finding_id=finding.id, body="Synthetic finding note"),
                        ChatMessage(context_type="engagement", context_id=eng.id, role="user", content="Synthetic chat"),
                        Setting(key="synthetic-retention", value="Synthetic setting")])
            db.commit()
            eid, fid = eng.id, finding.id
        thread_root = f'/api/chat/engagement/{eid}/threads'
        thread_id = client.post(thread_root, json={'title': 'Synthetic retained conversation'}).json()['id']
        assert client.post(thread_root+f'/{thread_id}/messages', json=[{'role':'user','content':'Synthetic thread recovery message'}]).status_code == 201
        image = io.BytesIO()
        Image.new('RGB', (16, 16), 'white').save(image, format='PNG')
        evidence = client.post(f'/api/findings/{fid}/screenshots', files={'file': ('synthetic-recovery.png', image.getvalue(), 'image/png')}).json()['id']
        derivative = client.post(f'/api/screenshots/{evidence}/redactions', json={'rectangles': [[0, 0, 8, 8]], 'note': 'Synthetic retained derivative'}).json()['id']
        assert client.patch(f'/api/findings/{fid}', json={'verification_evidence_ids': [derivative]}).status_code == 200
        revision = client.post(f"/api/engagements/{eid}/report", json={}).json()['revision_id']
        username = 'synthetic_recovery_reviewer_' + uuid.uuid4().hex[:8]
        user = client.post('/api/auth/users', json={'username': username, 'password': 'Synthetic-reviewer-recovery-2026'}).json()
        assert client.put(f'/api/auth/engagements/{eid}/members', json={'user_id': user['id'], 'role': 'editor'}).status_code == 200
        with AnonymousClient(app) as reviewer:
            login = reviewer.post('/api/auth/login', json={'username': username, 'password': 'Synthetic-reviewer-recovery-2026'})
            reviewer.headers['X-CSRF-Token'] = login.json()['csrf_token']
            assert reviewer.post(f'/api/engagements/{eid}/report/revisions/{revision}/reviews', json={'decision': 'approved', 'comment': 'Synthetic retained sign-off'}).status_code == 201
    # Simulate a live snapshot captured while a reply is running. Restore retains its
    # messages and startup explicitly marks the worker interrupted instead of losing it.
    with SessionLocal() as db:
        saved = db.query(ChatMessage).filter_by(thread_id=thread_id).one()
        partial = ChatMessage(thread_id=thread_id, context_type='engagement', context_id=eid,
                              role='assistant', content='Synthetic recovery partial reply')
        db.add(partial)
        db.flush()
        db.add(ChatRun(id=str(uuid.uuid4()), thread_id=thread_id, engagement_id=eid, actor_id=1,
                       request_id=str(uuid.uuid4()), model='synthetic', status='running',
                       user_message_id=saved.id, assistant_message_id=partial.id))
        db.add(ChatThreadRead(user_id=1, thread_id=thread_id, last_read_message_id=partial.id))
        db.commit()
    archive = tmp_path / "private.zip"
    destination = tmp_path / "restored"
    def run(*args):
        return subprocess.run([sys.executable, "-m", "backend.recovery", *map(str, args)], capture_output=True, text=True)
    assert run("backup", "--data-dir", os.environ["DATA_DIR"], "--output", archive).returncode == 0
    assert run("restore", "--archive", archive, "--destination", destination).returncode == 0
    with sqlite3.connect(destination / "offsec.db") as restored, sqlite3.connect(os.path.join(os.environ["DATA_DIR"], "offsec.db")) as original:
        tables = original.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        for (table,) in tables:
            source_rows = original.execute(f'SELECT * FROM "{table}"').fetchall()
            restored_rows = restored.execute(f'SELECT * FROM "{table}"').fetchall()
            if table in {"screenshots", "scan_job_files"}:
                from pathlib import Path
                columns = [column[1] for column in original.execute(f'PRAGMA table_info("{table}")')]
                index = columns.index("file_path")
                expected = []
                for row in source_rows:
                    values = list(row)
                    relative = Path(row[index]).resolve().relative_to(Path(os.environ["DATA_DIR"]).resolve())
                    values[index] = str(destination / relative)
                    assert Path(values[index]).read_bytes() == Path(row[index]).read_bytes()
                    expected.append(tuple(values))
                source_rows = expected
            assert restored_rows == source_rows, table
    smoke_command = [sys.executable, "-c",
        "from backend.tests.client import TestClient; from backend.main import app; "
        "client = TestClient(app).__enter__(); "
        "response = client.get('/api/engagements/" + str(eid) + "/report/download?format=pdf'); "
        "assert response.status_code == 200; assert response.content.startswith(b'%PDF'); "
        "history = client.get('/api/engagements/" + str(eid) + "/report/revisions').json(); "
        "assert history[0]['reviews'][0]['comment'] == 'Synthetic retained sign-off'; "
        "finding = client.get('/api/findings/" + str(fid) + "').json(); "
        "assert finding['verification_evidence_ids'] == [" + str(derivative) + "]; "
        "assert client.get('/api/screenshots/" + str(evidence) + "/file').status_code == 200; "
        "assert client.get('/api/screenshots/" + str(derivative) + "/file').status_code == 200; "
        "threads = client.get('/api/chat/engagement/" + str(eid) + "/threads').json(); "
        "assert any(t['title'] == 'Synthetic retained conversation' and t['unread_count'] == 0 for t in threads); "
        "messages = client.get('/api/chat/engagement/" + str(eid) + "/threads/" + thread_id + "/messages').json(); "
        "assert messages[0]['content'] == 'Synthetic thread recovery message'; "
        "run = client.get('/api/assistant/engagements/" + str(eid) + "/threads/" + thread_id + "/runs/latest').json(); "
        "assert run['status'] == 'interrupted'; assert run['content'] == 'Synthetic recovery partial reply'"]
    smoke = subprocess.run(smoke_command,
        env={**os.environ, "DATA_DIR": str(destination)}, capture_output=True, text=True)
    assert smoke.returncode == 0, smoke.stderr
    mount_source, runtime_root = tmp_path / "mount-source", tmp_path / "mounted-runtime"
    result = run("restore", "--archive", archive, "--destination", mount_source, "--runtime-data-dir", runtime_root)
    assert result.returncode == 0, result.stderr
    with sqlite3.connect(mount_source / "offsec.db") as connection:
        assert all(value.startswith(str(runtime_root) + "/") for (value,) in connection.execute("SELECT file_path FROM screenshots"))
    mount_source.rename(runtime_root)  # Simulate mounting the restored storage at its runtime location.
    smoke = subprocess.run(smoke_command, env={**os.environ, "DATA_DIR": str(runtime_root)}, capture_output=True, text=True)
    assert smoke.returncode == 0, smoke.stderr
    rejected = run("restore", "--archive", archive, "--destination", tmp_path / "invalid-runtime", "--runtime-data-dir", "relative/path")
    assert rejected.returncode != 0
    assert not (tmp_path / "invalid-runtime").exists()
    assert run("restore", "--archive", archive, "--destination", destination).returncode != 0
    damaged = tmp_path / "damaged.zip"
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(damaged, "w") as target:
        for name in source.namelist():
            target.writestr(name, b"corrupt" if name == "offsec.db" else source.read(name))
    assert run("restore", "--archive", damaged, "--destination", tmp_path / "rejected").returncode != 0
    assert not (tmp_path / "rejected").exists()


def test_recovery_remaps_files_and_refuses_missing_evidence(tmp_path):
    import sqlite3
    from backend.recovery import create_backup, restore_backup
    import pytest
    source = tmp_path / "source #?"
    source.mkdir()
    uploads = source / "uploads"
    uploads.mkdir()
    evidence = uploads / "offsec.db"  # A nested filename must not be mistaken for SQLite itself.
    evidence.write_bytes(b"synthetic evidence")
    with sqlite3.connect(source / "offsec.db") as connection:
        connection.execute("CREATE TABLE screenshots (id INTEGER PRIMARY KEY, file_path TEXT)")
        connection.execute("INSERT INTO screenshots VALUES (1, ?)", (str(evidence),))
    archive = tmp_path / "recovery.zip"
    create_backup(source, archive)
    destination = tmp_path / "destination"
    restore_backup(archive, destination)
    with sqlite3.connect(destination / "offsec.db") as connection:
        (mapped,) = connection.execute("SELECT file_path FROM screenshots").fetchone()
        assert mapped == str(destination / "uploads" / "offsec.db")
    assert (destination / "uploads" / "offsec.db").read_bytes() == evidence.read_bytes()
    evidence.unlink()
    with pytest.raises(ValueError, match="Referenced file"):
        create_backup(source, tmp_path / "must-not-exist.zip")
    assert not (tmp_path / "must-not-exist.zip").exists()
