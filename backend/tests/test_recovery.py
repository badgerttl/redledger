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
    from backend.models import EngagementNote, FindingNote, ChatMessage, Setting, FindingHistory
    with TestClient(app) as client:
        with SessionLocal() as db:
            eng = Engagement(name="Synthetic recovery fixture")
            db.add(eng)
            db.flush()
            finding = Finding(engagement_id=eng.id, title="Synthetic retention", remediation_owner="Synthetic recovery owner", due_date="2027-01-14", retest_result="passed")
            db.add(finding)
            db.flush()
            db.add_all([FindingHistory(finding_id=finding.id, changes_json='{"status":{"before":"reported","after":"remediated"}}'), EngagementNote(engagement_id=eng.id, body="Synthetic engagement note"),
                        FindingNote(finding_id=finding.id, body="Synthetic finding note"),
                        ChatMessage(context_type="engagement", context_id=eng.id, role="user", content="Synthetic chat"),
                        Setting(key="synthetic-retention", value="Synthetic setting")])
            db.commit()
            eid = eng.id
        assert client.post(f"/api/engagements/{eid}/report", json={}).status_code == 200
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
    smoke = subprocess.run([sys.executable, "-c",
        "from backend.tests.client import TestClient; from backend.main import app; "
        "client = TestClient(app).__enter__(); "
        "response = client.get('/api/engagements/" + str(eid) + "/report/download?format=pdf'); "
        "assert response.status_code == 200; assert response.content.startswith(b'%PDF')"],
        env={**os.environ, "DATA_DIR": str(destination)}, capture_output=True, text=True)
    assert smoke.returncode == 0, smoke.stderr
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
    source = tmp_path / "source"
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
