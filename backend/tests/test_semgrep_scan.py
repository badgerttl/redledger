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
            response = client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo', 'profile': 'bundled'})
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
        response = client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo', 'profile': 'bundled'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'completed' and job['findings_count'] == 0
        assert job['source_sha256'] != original_hash
        assert len(client.get(f'/api/engagements/{eid}/semgrep').json()) == 1


def test_scanner_missing_binary_and_invalid_source(monkeypatch, tmp_path):
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        monkeypatch.setenv('REDLEDGER_SEMGREP_BINARY', '/missing/synthetic-semgrep')
        assert client.get(f'/api/engagements/{eid}/semgrep/scanner').json()['available'] is False
        assert client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo', 'profile': 'bundled'}).status_code == 503
        monkeypatch.setattr(runner, 'executable', lambda: '/bin/false')
        for name in ['../outside', '/tmp', '.', 'missing', 'bad\\path']:
            assert client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': name, 'profile': 'bundled'}).status_code == 422
        (tmp_path / 'uploads/link').symlink_to(tmp_path / 'uploads/synthetic-repo', target_is_directory=True)
        assert client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'link', 'profile': 'bundled'}).status_code == 422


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
        assert member.post(root, json={'repository': 'synthetic-repo', 'profile': 'bundled'}).status_code == 403
        assert member.get(f'/api/engagements/{other}/semgrep/scans').status_code == 404
        assert member.get(root).status_code == 200
        response = client.post(root, json={'repository': 'synthetic-repo', 'profile': 'bundled'})
        assert response.status_code == 202
        scan_id = response.json()['id']
        assert client.post(root, json={'repository': 'synthetic-repo', 'profile': 'bundled'}).status_code == 409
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
        response = client.post(root, json={'repository': 'synthetic-repo', 'profile': 'bundled'})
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
        response = client.post(root, json={'repository': 'synthetic-repo', 'profile': 'bundled'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'failed' and 'output exceeds' in job['error_message']
        async def slow_snapshot(*args):
            await asyncio.sleep(30)
        monkeypatch.setattr(runner, 'snapshot', slow_snapshot)
        monkeypatch.setattr(runner, 'MAX_SECONDS', 0.05)
        response = client.post(root, json={'repository': 'synthetic-repo', 'profile': 'bundled'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'failed' and 'configured time limit' in job['error_message']


def test_oversized_supported_files_report_partial_scan(monkeypatch, tmp_path):
    if not runner.executable():
        pytest.skip('Install pinned Semgrep runtime')
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path, 'print("Synthetic safe input")\n')
        (tmp_path / 'uploads/synthetic-repo/oversized.py').write_bytes(b'#' * (1024 * 1024 + 1))
        response = client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo', 'profile': 'bundled'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'partial'
        assert job['findings_count'] == 0 and job['skipped_files'] >= 1
        assert 'supported source files' in job['error_message']


def test_web_audit_detects_typescript_flaws_and_explains_skips(monkeypatch, tmp_path):
    if not runner.executable():
        pytest.skip('Install pinned Semgrep runtime')
    source = '''const express = require('express');
const mysql = require('mysql');
const axios = require('axios');
const child = require('child_process');
const fs = require('fs');
function syntheticHandler(req: any, res: any) {
  mysql.query("SELECT * FROM demo WHERE id=" + req.query.id);
  axios.get(req.query.url);
  fs.readFile(req.query.path, function() {});
  child.exec(req.query.command);
  res.send(req.query.html);
}
'''
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        root = tmp_path / 'uploads/synthetic-repo'
        (root / 'example.ts').write_text(source)
        (root / 'README.md').write_text('Synthetic documentation')
        (root / 'package.json').write_text('{"name":"synthetic-fixture"}')
        (root / 'node_modules').mkdir()
        (root / 'node_modules/dependency.js').write_text('Synthetic excluded dependency')
        response = client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo', 'profile': 'bundled'})
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'completed', job
        assert job['rule_count'] == 103 and 8 < job['rules_run'] <= 103
        assert job['coverage_available'] is True
        assert job['skipped_reasons']['not_selected_by_engine'] >= 1
        assert job['skipped_reasons']['excluded_directory'] == 1
        assert any(item['path'] == 'package.json' and item['reason'] == 'not_selected_by_engine' for item in job['skipped_details'])
        assert job['skipped_files'] >= 2
        results = client.get(f'/api/engagements/{eid}/semgrep').json()
        expected = {'node_sqli_injection', 'node_ssrf', 'generic_path_traversal', 'generic_os_command_exec', 'express_xss'}
        assert expected <= {row['check_id'] for row in results}
        assert all(not row['check_id'].startswith('/tmp') for row in results)


def test_skip_details_are_bounded_and_old_history_is_not_inferred(monkeypatch, tmp_path):
    source = tmp_path / 'source'; source.mkdir()
    destination = tmp_path / 'snapshot'; destination.mkdir()
    (source / 'example.py').write_text('print("Synthetic safe fixture")')
    for index in range(205):
        (source / f'synthetic-{index}.md').write_text('Synthetic documentation')
    _, skipped, _, diagnostics = asyncio.run(runner.snapshot(source, destination))
    assert skipped == 0
    for index in range(205):
        runner.record_skip(diagnostics, f'synthetic-{index}.md', 'not_selected_by_engine')
    assert len(diagnostics['details']) == 200 and diagnostics['truncated']
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        with SessionLocal() as db:
            db.add(SemgrepScan(engagement_id=eid, repository='synthetic-repo', status='completed', rule_pack='redledger-baseline-v1'))
            db.commit()
        history = client.get(f'/api/engagements/{eid}/semgrep/scans').json()[0]
        assert history['coverage_available'] is False
        assert history['rule_count'] is None and history['rules_run'] is None


def test_settings_control_scope_and_are_validated(monkeypatch, tmp_path):
    from backend.semgrep_settings import ScanSettings
    source = tmp_path / 'source'; source.mkdir()
    for directory in ['.hidden', 'node_modules', '.git']:
        (source / directory).mkdir()
        (source / directory / 'sample.go').write_text('package synthetic\n')
    (source / 'sample.go').write_text('package synthetic\n')
    destination = tmp_path / 'snapshot'; destination.mkdir()
    _, _, _, details = asyncio.run(runner.snapshot(source, destination, ScanSettings(include_hidden_directories=True, excluded_directories=[])))
    assert set(details['copied']) == {'sample.go', '.hidden/sample.go', 'node_modules/sample.go'}
    assert any(row['path'] == '.git' and row['kind'] == 'directory' for row in details['details'])
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        root = f'/api/engagements/{eid}/semgrep/scans'
        for settings in [{'workers': 99}, {'timeout_seconds': 0}, {'max_source_bytes': 999999999999}, {'excluded_directories': ['../outside']}]:
            response = client.post(root, json={'repository': 'synthetic-repo', 'profile': 'bundled', 'settings': settings})
            assert response.status_code == 422
        assert client.post(root, json={'repository': 'synthetic-repo', 'profile': 'https://invalid.example/rules'}).status_code == 422


def test_default_profile_failure_never_falls_back(monkeypatch, tmp_path):
    from backend import semgrep_profiles
    observed = []
    async def unavailable(profile, refresh=False):
        observed.append(profile)
        raise semgrep_profiles.ProfileError('Synthetic official registry unavailable')
    monkeypatch.setattr(semgrep_profiles, 'resolve_profile', unavailable)
    monkeypatch.setattr(runner, 'executable', lambda: '/bin/false')
    with TestClient(app) as client:
        eid = prepare(client, monkeypatch, tmp_path)
        response = client.post(f'/api/engagements/{eid}/semgrep/scans', json={'repository': 'synthetic-repo', 'settings': {'workers': 1, 'timeout_seconds': 600}})
        assert response.status_code == 202
        assert response.json()['profile'] == 'default'
        job = wait(client, eid, response.json()['id'])
        assert job['status'] == 'failed'
        assert job['settings']['workers'] == 1 and job['settings']['timeout_seconds'] == 600
        assert observed == ['default']
        assert client.get(f'/api/engagements/{eid}/semgrep').json() == []
