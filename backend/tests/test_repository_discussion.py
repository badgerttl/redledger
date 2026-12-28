import copy
import json
import uuid

import httpx
from fastapi.testclient import TestClient as AnonymousClient
from backend.main import app
from backend.tests.client import TestClient


def setup(client, tmp_path, monkeypatch):
    monkeypatch.setenv('SCAN_DIR', str(tmp_path))
    monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'true')
    monkeypatch.setenv('LLM_PROXY_URL', 'http://synthetic.invalid')
    eid = client.post('/api/engagements', json={'name': 'Synthetic route tracing'}).json()['id']
    result = client.post(f'/api/engagements/{eid}/semgrep/bulk', json=[{
        'path': 'fixture/routes/profile.ts', 'line': 2, 'message': 'Synthetic review',
        'lines': 'export function profile() {}'}]).json()[0]
    upload = client.post('/api/code-scanner/upload-directory',
        data={'paths_json': json.dumps(['fixture/routes/profile.ts', 'fixture/server.ts', 'fixture/.env'])},
        files=[('files', ('profile.ts', 'export function profile() {}\n// synthetic handler')),
               ('files', ('server.ts', 'import {profile} from "./routes/profile";\napp.get("/synthetic/profile", profile);')),
               ('files', ('.env', 'SECRET_SYNTHETIC_DO_NOT_SEND=abc'))])
    assert upload.status_code == 200, upload.text
    return eid, f"/api/engagements/{eid}/semgrep/{result['id']}/remediation"


def test_cross_file_lookup_and_preview_integrity(tmp_path, monkeypatch):
    sent = []
    async def reply(self, url, **kwargs):
        sent.append(copy.deepcopy(kwargs['json']))
        if len(sent) == 1:
            message = {'content': None, 'tool_calls': [{'id': 'lookup1', 'type': 'function', 'function': {
                'name': 'search_repo', 'arguments': json.dumps({'query': 'profile'})}}]}
        elif len(sent) == 2:
            message = {'content': None, 'tool_calls': [{'id': 'lookup2', 'type': 'function', 'function': {
                'name': 'read_file', 'arguments': json.dumps({'path': 'server.ts'})}}]}
        else:
            message = {'content': 'GET /synthetic/profile is registered in server.ts:2.'}
        return httpx.Response(200, request=httpx.Request('POST', url), json={'choices': [{'message': message}]})
    with TestClient(app) as client:
        eid, path = setup(client, tmp_path, monkeypatch)
        monkeypatch.setattr(httpx.AsyncClient, 'post', reply)
        # Never follow a file or repository symlink outside the selected upload.
        (tmp_path / 'outside.txt').write_text('OUTSIDE_SYNTHETIC')
        (tmp_path / 'fixture/link.ts').symlink_to(tmp_path / 'outside.txt')
        (tmp_path / 'linked').symlink_to(tmp_path / 'fixture', target_is_directory=True)
        for repo in ('../fixture', 'linked'):
            assert client.post(path+'/context', json={'repository': repo}).status_code in {409, 422}
        preview = client.post(path+'/context', json={'repository': 'fixture'}).json()
        assert set(preview['files']) == {'routes/profile.ts', 'server.ts'}
        assert 'SECRET_SYNTHETIC' not in json.dumps(preview)
        initial = json.loads(preview['context'])
        assert initial['finding_file']['path'] == 'routes/profile.ts'
        assert 'app.get' not in preview['context']  # only the affected file is sent upfront
        body = {'model': 'synthetic', 'question': 'What endpoint does this affect?', 'consent': True,
                'repository': 'fixture', 'context_revision': preview['context_revision'],
                'revision': client.get(path).json()['revision']}
        assert client.post(path, json={**body, 'consent': False}).status_code == 403
        assert client.post(path, json={**body, 'context_revision': 'stale'}).status_code == 409
        assert not sent
        result = client.post(path, json=body)
        assert result.status_code == 200, result.text
        assert len(sent) == 3
        assert 'app.get' not in json.dumps(sent[0])
        assert 'app.get' in json.dumps(sent[-1])
        assert 'OUTSIDE_SYNTHETIC' not in json.dumps(sent)
        assert 'SECRET_SYNTHETIC' not in json.dumps(sent)
        assert len(result.json()['history'][-1]['lookups']) == 2
        assert client.post(path, json=body).status_code == 409
        body['revision'] = result.json()['revision']
        (tmp_path / 'fixture/server.ts').write_text('// changed synthetic source')
        assert client.post(path, json=body).status_code == 409
        assert len(sent) == 3


def test_repository_access_and_provider_failure(tmp_path, monkeypatch):
    async def failed(self, url, **kwargs):
        return httpx.Response(400, request=httpx.Request('POST', url), text='SECRET_PROVIDER_ERROR')
    with TestClient(app) as admin, AnonymousClient(app) as member:
        eid, path = setup(admin, tmp_path, monkeypatch)
        username = 'synthetic_' + uuid.uuid4().hex[:8]
        password = 'Synthetic-member-password-2026'
        user = admin.post('/api/auth/users', json={'username': username, 'password': password}).json()
        admin.put(f'/api/auth/engagements/{eid}/members', json={'user_id': user['id'], 'role': 'editor'})
        member.headers['X-CSRF-Token'] = member.post('/api/auth/login', json={'username': username, 'password': password}).json()['csrf_token']
        assert member.post(path+'/context', json={'repository': 'fixture'}).status_code == 403
        assert member.post(path+'/context', json={}).status_code == 200
        preview = admin.post(path+'/context', json={'repository': 'fixture'}).json()
        body = {'model': 'synthetic', 'question': 'Trace this route', 'consent': True, 'repository': 'fixture',
                'context_revision': preview['context_revision'], 'revision': admin.get(path).json()['revision']}
        assert member.post(path, json=body).status_code == 403
        monkeypatch.setattr(httpx.AsyncClient, 'post', failed)
        response = admin.post(path, json=body)
        assert response.status_code == 502 and 'SECRET_PROVIDER_ERROR' not in response.text
        assert admin.get(path).json()['history'] == []
