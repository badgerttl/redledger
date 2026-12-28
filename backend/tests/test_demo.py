"""The demo CLI must never seed an existing application directory."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys


def run_demo(path):
    return subprocess.run([sys.executable, '-m', 'backend.demo', '--synthetic-only', '--data-dir', str(path)],
                          env={**os.environ, 'REDLEDGER_DEMO_PASSWORD': 'Synthetic-demo-test-password'},
                          capture_output=True, text=True, timeout=90)


def test_demo_api_seed_is_repeatable_without_duplicate_records(tmp_path):
    directory = tmp_path / 'synthetic-demo'
    first = run_demo(directory)
    assert first.returncode == 0, first.stderr
    receipt = json.loads((directory / '.redledger-demo.json').read_text())
    assert receipt['status'] == 'complete'
    with sqlite3.connect(directory / 'offsec.db') as db:
        counts = {table: db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                  for table in ('engagements', 'findings', 'screenshots', 'report_revisions', 'report_reviews', 'finding_history')}
        assert counts['engagements'] == 1 and counts['findings'] == 5
        assert counts['screenshots'] == 2 and counts['report_revisions'] == 2 and counts['report_reviews'] == 1
        assert counts['finding_history'] >= 10
        snapshots = [json.loads(row[0]) for row in db.execute('SELECT snapshot_json FROM report_revisions')]
        assert all(len(s['selected_finding_ids']) == 4 for s in snapshots)
        assert all(s['selected_evidence_ids'] == [receipt['evidence_ids'][1]] for s in snapshots)
    before = (directory / 'offsec.db').read_bytes()
    second = run_demo(directory)
    assert second.returncode == 0, second.stderr
    assert 'no records changed' in second.stdout
    assert (directory / 'offsec.db').read_bytes() == before
    assert 'Synthetic-demo-test-password' not in first.stdout + second.stdout


def test_demo_refuses_existing_unmarked_directory_without_reading_database(tmp_path):
    directory = tmp_path / 'existing'
    directory.mkdir()
    sentinel = directory / 'offsec.db'
    sentinel.write_bytes(b'Synthetic sentinel: must not be opened as SQLite')
    result = run_demo(directory)
    assert result.returncode != 0
    assert 'Refusing existing directory' in result.stderr
    assert sentinel.read_bytes() == b'Synthetic sentinel: must not be opened as SQLite'
    assert not (directory / '.redledger-demo.json').exists()
