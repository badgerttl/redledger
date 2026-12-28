"""Exercise local scans only on invented source; source is never executed."""
import asyncio
import json
from pathlib import Path
import time
import uuid
import pytest
from fastapi.testclient import TestClient as PlainClient
from backend.main import app
from backend.tests.client import TestClient
from backend.database import SessionLocal
from backend.models import SemgrepScan
from backend import semgrep_runner as runner


def prepare(client, monkeypatch, tmp_path, content='def calculate(value):\n    return eval(value)\n'):
    monkeypatch.setenv('SCAN_DIR', str(tmp_path / 'uploads'))
    eid = client.post('/api/engagements', json={'name': 'Synthetic Semgrep scan'}).json()['id']
    response = client.post('/api/code-scanner/upload-directory', files=[('files', ('sample.py', content.encode(), 'text/plain'))], data={'paths_json': json.dumps(['synthetic-repo/sample.py'])})
    assert response.status_code == 200, response.text
    return eid


def wait(client, eid, scan_id):
    for _ in range(600):
        jobs = client.get(f'/api/engagements/{eid}/semgrep/scans').json()
        job = next(row for row in jobs if row['id'] == scan_id)
        if job['status'] not in {'queued', 'running'}:
            return job
        time.sleep(0.1)
    pytest.fail('Synthetic Semgrep scan did not finish')


def test_real_semgrep_scans_deduplicates_and_supports_zero_findings(monkeypatch, tmp_path):
    if not runner.executable():
        pytest.skip('Install pinned Semgrep runtime to run real scanner regression')
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        for _ in range(2):
            response = client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo'})
            assert response.status_code == 202, response.text
            job = wait(client, eid, response.json()['id'])
            assert job['status'] == 'completed', job
            assert job['findings_count'] == 1 and job['scanned_files'] == 1
            assert len(job['source_sha256']) == 64
        results = client.get(f'/api/engagements/{eid}/semgrep').json()
        assert len(results) == 1
        assert results[0]['path'] == 'synthetic-repo/sample.py'
        assert results[0]['check_id'].endswith('python-dynamic-eval')
        original_hash = job['source_sha256']
        (tmp_path / 'uploads/synthetic-repo/sample.py').write_text('print("Synthetic safe fixture")\n')
        response = client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'completed' and job['findings_count'] == 0
        assert job['source_sha256'] != original_hash
        assert len(client.get(f'/api/engagements/{eid}/semgrep').json()) == 1


def test_scanner_missing_binary_and_invalid_source(monkeypatch, tmp_path):
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        monkeypatch.setenv('REDLEDGER_SEMGREP_BINARY', '/missing/synthetic-semgrep')
        assert client.get(f'/api/engagements/{eid}/semgrep/scanner').json()['available'] is False
        assert client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo'}).status_code == 503
        monkeypatch.setattr(runner, 'executable', lambda: '/bin/false')
        for name in ['../outside', '/tmp', '.', 'missing', 'bad\\path']:
            assert client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': name}).status_code == 422
        (tmp_path / 'uploads/link').symlink_to(tmp_path / 'uploads/synthetic-repo', target_is_directory=True)
        assert client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'link'}).status_code == 422


def test_scan_cancel_timeout_and_membership_boundaries(monkeypatch, tmp_path):
    executable = tmp_path / 'synthetic-scanner'
    executable.write_text('#!/usr/bin/python3\nimport time\ntime.sleep(30)\n')
    executable.chmod(0o700)
    monkeypatch.setattr(runner, 'executable', lambda: str(executable))
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        other = client.post('/api/engagements', json={'name': 'Synthetic other scan owner'}).json()['id']
        user_name = 'sg_' + uuid.uuid4().hex[:8]
        user = client.post('/api/auth/users', json={'username': user_name, 'password': 'Synthetic-scan-password-2026'}).json()
        client.put(f'/api/auth/engagements/{eid}/members', json={'user_id': user['id'], 'role': 'viewer'})
        member = PlainClient(app)
        login = member.post('/api/auth/login', json={'username': user_name, 'password': 'Synthetic-scan-password-2026'})
        member.headers['X-CSRF-Token'] = login.json()['csrf_token']
        root = f'/api/engagements/{eid}/semgrep/scans'
        assert member.post(root, json={'repository': 'synthetic-repo'}).status_code == 403
        assert member.get(f'/api/engagements/{other}/semgrep/scans').status_code == 404
        assert member.get(root).status_code == 200
        response = client.post(root, json={'repository': 'synthetic-repo'})
        assert response.status_code == 202
        scan_id = response.json()['id']
        assert client.post(root, json={'repository': 'synthetic-repo'}).status_code == 409
        assert client.post(f'/api/engagements/{other}/semgrep/scans/{scan_id}/cancel').status_code == 422
        assert member.post(root + f'/{scan_id}/cancel').status_code == 403
        response = client.post(root + f'/{scan_id}/cancel')
        assert response.json()['status'] == 'cancelled'
        for _ in range(100):
            if not runner._tasks:
                break
            time.sleep(0.05)
        assert not runner._tasks
        monkeypatch.setattr(runner, 'MAX_SECONDS', 0.05)
        response = client.post(root, json={'repository': 'synthetic-repo'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'failed' and 'limit' in job['error_message']
        assert client.get(f'/api/engagements/{eid}/semgrep').json() == []
        member.close()


def test_source_snapshot_rejects_symlinks_and_limits(monkeypatch, tmp_path):
    source = tmp_path / 'source'; source.mkdir()
    destination = tmp_path / 'snapshot'; destination.mkdir()
    outside = tmp_path / 'outside.py'; outside.write_text('SYNTHETIC_OUTSIDE')
    (source / 'link.py').symlink_to(outside)
    with pytest.raises(runner.ScanError):
        asyncio.run(runner.snapshot(source, destination))
    assert not (destination / 'link.py').exists()
    (source / 'link.py').unlink()
    (source / 'safe.py').write_text('print("Synthetic safe input")')
    monkeypatch.setattr(runner, 'MAX_BYTES', 1)
    with pytest.raises(runner.ScanError, match='source scan limit'):
        asyncio.run(runner.snapshot(source, destination))


def test_partial_and_restart_states_retain_results(monkeypatch, tmp_path):
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        with SessionLocal() as db:
            row = SemgrepScan(engagement_id=eid, repository='synthetic-repo', status='running')
            db.add(row); db.commit(); db.refresh(row); scan_id = row.id
        runner.store_results(scan_id, {'results': [], 'errors': [{'message': 'SYNTHETIC_PRIVATE_ERROR'}], 'paths': {'scanned': ['sample.py']}}, 'a' * 64, 1)
        job = client.get(f'/api/engagements/{eid}/semgrep/scans').json()[0]
        assert job['status'] == 'partial' and job['error_count'] == 1
        assert 'SYNTHETIC_PRIVATE_ERROR' not in job['error_message']
        with SessionLocal() as db:
            db.add(SemgrepScan(engagement_id=eid, repository='synthetic-repo', status='running')); db.commit()
        runner.recover_interrupted()
        job = client.get(f'/api/engagements/{eid}/semgrep/scans').json()[0]
        assert job['status'] == 'interrupted'


def test_snapshot_timeout_and_output_cap(monkeypatch, tmp_path):
    executable = tmp_path / 'synthetic-output-scanner'
    executable.write_text('#!/usr/bin/python3\nimport sys\nwhile True:\n    sys.stdout.write("x" * 65536)\n    sys.stdout.flush()\n')
    executable.chmod(0o700)
    monkeypatch.setattr(runner, 'executable', lambda: str(executable))
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        root = f'/api/engagements/{eid}/semgrep/scans'
        monkeypatch.setattr(runner, 'MAX_OUTPUT_BYTES', 1024)
        response = client.post(root, json={'repository': 'synthetic-repo'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'failed' and 'output exceeds' in job['error_message']
        async def slow_snapshot(*args):
            await asyncio.sleep(30)
        monkeypatch.setattr(runner, 'snapshot', slow_snapshot)
        monkeypatch.setattr(runner, 'MAX_SECONDS', 0.05)
        response = client.post(root, json={'repository': 'synthetic-repo'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'failed' and 'five-minute limit' in job['error_message']


def test_oversized_supported_files_report_partial_scan(monkeypatch, tmp_path):
    if not runner.executable():
        pytest.skip('Install pinned Semgrep runtime')
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path, 'print("Synthetic safe input")\n')
        (tmp_path / 'uploads/synthetic-repo/oversized.py').write_bytes(b'#' * (runner.MAX_FILE_BYTES + 1))
        response = client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'partial'
        assert job['findings_count'] == 0 and job['skipped_files'] >= 1
        assert 'supported source files' in job['error_message']
