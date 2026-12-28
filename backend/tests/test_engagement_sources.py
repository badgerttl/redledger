"""Synthetic API coverage for engagement-associated source traversal."""
import json
from contextlib import contextmanager
import uuid

from fastapi.testclient import TestClient as AnonymousClient
from backend.database import SessionLocal
from backend.main import app
from backend.models import ScanJob, ScanJobFile, SemgrepScan
from backend.tests.client import TestClient
from backend.tests.test_engagement_assistant import provider, tool_results


@contextmanager
def fixture(client, tmp_path, monkeypatch):
    monkeypatch.setenv('SCAN_DIR', str(tmp_path / 'scan'))
    monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'true')
    monkeypatch.setenv('LLM_PROXY_URL', 'http://synthetic.invalid')
    ids = [client.post('/api/engagements', json={'name': name}).json()['id']
           for name in ('Synthetic source access', 'Synthetic separate source')]
    for name, files in {
        'fixture': {'router.ts': 'import {users} from "./routes/users";\napp.get("/synthetic/users", users);',
                    'routes/users.ts': 'export function users() { return "synthetic"; }',
                    '.env': 'SYNTHETIC_SECRET_SOURCE_DO_NOT_SHARE=hidden'},
        'reviewed': {'app.py': 'def synthetic_reviewed(): pass'},
        'unassociated': {'app.py': 'SYNTHETIC_UNASSOCIATED_DO_NOT_SHARE'},
        'other': {'app.py': 'SYNTHETIC_OTHER_SOURCE_DO_NOT_SHARE'},
    }.items():
        paths = [name + '/' + path for path in files]
        response = client.post('/api/code-scanner/upload-directory', data={'paths_json': json.dumps(paths)},
                               files=[('files', (path, content)) for path, content in files.items()])
        assert response.status_code == 200, response.text
    outside = tmp_path / 'outside.py'
    outside.write_text('SYNTHETIC_OUTSIDE_DO_NOT_SHARE')
    (tmp_path / 'scan/fixture/link.py').symlink_to(outside)
    (tmp_path / 'scan/linked').symlink_to(tmp_path, target_is_directory=True)
    with SessionLocal() as db:
        db.add_all([SemgrepScan(engagement_id=ids[0], repository='fixture', status='completed'),
                    SemgrepScan(engagement_id=ids[0], repository='linked', status='completed'),
                    SemgrepScan(engagement_id=ids[1], repository='other', status='completed')])
        job = ScanJob(engagement_id=ids[0], model='synthetic', status='done')
        db.add(job); db.flush()
        db.add_all([ScanJobFile(job_id=job.id, filename='app.py', file_path=str(tmp_path / 'scan/reviewed/app.py')),
                    ScanJobFile(job_id=job.id, filename='outside.py', file_path=str(outside))])
        db.commit()
    try:
        yield ids
    finally:
        # These fixtures deliberately contain external and invalid references.
        # Remove them before temporary paths disappear or later recovery tests run.
        for engagement_id in ids:
            response = client.delete(f'/api/engagements/{engagement_id}')
            assert response.status_code == 204, response.text


def body():
    return {'model': 'synthetic', 'messages': [{'role': 'user', 'content': 'What routes are registered in the engagement source?'}], 'stream': True}


def test_source_tools_follow_routes_only_in_associated_uploads(tmp_path, monkeypatch):
    with TestClient(app) as client, fixture(client, tmp_path, monkeypatch) as (eid, _):
        sent = provider(monkeypatch, [
            [('list_source_files', {})],
            [('list_source_files', {'repository': 'fixture'}), ('search_source', {'repository': 'fixture', 'query': 'users'})],
            [('read_source_file', {'repository': 'fixture', 'path': 'router.ts'}),
             ('read_source_file', {'repository': 'fixture', 'path': 'routes/users.ts'}),
             ('read_source_file', {'repository': 'reviewed', 'path': 'app.py'})],
            [('read_source_file', {'repository': 'other', 'path': 'app.py'}),
             ('read_source_file', {'repository': 'unassociated', 'path': 'app.py'}),
             ('read_source_file', {'repository': 'fixture', 'path': '../outside.py'}),
             ('read_source_file', {'repository': 'linked', 'path': 'outside.py'})],
        ], answer='GET /synthetic/users is registered in fixture/router.ts:2.')
        response = client.post(f'/api/assistant/engagements/{eid}/chat', json=body())
        assert response.status_code == 200, response.text
        assert 'GET /synthetic/users' in response.text
        all_sent = json.dumps(sent)
        for marker in ('SYNTHETIC_SECRET_SOURCE_DO_NOT_SHARE', 'SYNTHETIC_UNASSOCIATED_DO_NOT_SHARE',
                       'SYNTHETIC_OTHER_SOURCE_DO_NOT_SHARE', 'SYNTHETIC_OUTSIDE_DO_NOT_SHARE', str(tmp_path)):
            assert marker not in all_sent, marker
        assert 'app.get' not in json.dumps(sent[0]), 'Source should be retrieved on demand'
        assert 'app.get' in all_sent and 'synthetic_reviewed' in all_sent
        results = tool_results(sent[-1])
        names = {item['repository'] for item in results[0]['repositories']}
        assert names == {'fixture', 'reviewed', 'linked'}
        assert len([item for item in results if 'error' in item]) == 4
        assert any(item.get('excluded_count') == 2 for item in results)
        assert any(item.get('source_sha256') for item in results)


def test_source_library_remains_admin_only(tmp_path, monkeypatch):
    with TestClient(app) as admin, AnonymousClient(app) as member, fixture(admin, tmp_path, monkeypatch) as (eid, _):
        username = 'source_' + uuid.uuid4().hex[:8]
        password = 'Synthetic-member-password-2026'
        user = admin.post('/api/auth/users', json={'username': username, 'password': password}).json()
        admin.put(f'/api/auth/engagements/{eid}/members', json={'user_id': user['id'], 'role': 'editor'})
        member.headers['X-CSRF-Token'] = member.post('/api/auth/login', json={'username': username, 'password': password}).json()['csrf_token']
        sent = provider(monkeypatch, [[('read_source_file', {'repository': 'fixture', 'path': 'router.ts'})]])
        response = member.post(f'/api/assistant/engagements/{eid}/chat', json=body())
        assert response.status_code == 200
        assert 'administrator' in tool_results(sent[-1])[0]['error'].lower()
        assert 'app.get' not in json.dumps(sent)
