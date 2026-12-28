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
        # Normal chat sends directly; the optional preview still detects stale source.
        direct = {key: value for key, value in body.items() if key not in {'consent', 'context_revision'}}
        result = client.post(path, json=direct)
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


def test_direct_chat_retains_long_replies_and_continues_length_limit(tmp_path, monkeypatch):
    sent = []
    first_fragment = 'Synthetic explanation. ' * 1300 + '\n```text\n'
    async def reply(self, url, **kwargs):
        sent.append(copy.deepcopy(kwargs['json']))
        content = first_fragment if len(sent) == 1 else 'completed synthetic example\n```\nFinal paragraph.'
        return httpx.Response(200, request=httpx.Request('POST', url), json={'choices': [{
            'message': {'content': content}, 'finish_reason': 'length' if len(sent) == 1 else 'stop'}]})
    with TestClient(app) as client:
        _, path = setup(client, tmp_path, monkeypatch)
        monkeypatch.setattr(httpx.AsyncClient, 'post', reply)
        response = client.post(path, json={'model': 'synthetic', 'question': 'Explain the code in detail',
                                          'revision': client.get(path).json()['revision']})
        assert response.status_code == 200, response.text
        saved = response.json()['history'][-1]
        assert saved['content'] == first_fragment + 'completed synthetic example\n```\nFinal paragraph.'
        assert not saved['truncated']
        assert len(saved['content']) > 24000
        assert len(sent) == 2
        assert sent[0]['max_tokens'] == 8192
        assert sent[1]['messages'][-2]['content'] == first_fragment
        assert 'Continue exactly' in sent[1]['messages'][-1]['content']
        assert client.get(path).json()['history'][-1]['content'] == saved['content']


def test_repeated_length_limits_are_visible_and_bounded(tmp_path, monkeypatch):
    sent = []
    async def reply(self, url, **kwargs):
        sent.append(copy.deepcopy(kwargs['json']))
        return httpx.Response(200, request=httpx.Request('POST', url), json={'choices': [{
            'message': {'content': f'Synthetic fragment {len(sent)}. '}, 'finish_reason': 'length'}]})
    with TestClient(app) as client:
        _, path = setup(client, tmp_path, monkeypatch)
        monkeypatch.setattr(httpx.AsyncClient, 'post', reply)
        response = client.post(path, json={'model': 'synthetic', 'question': 'Explain the code in detail',
                                          'revision': client.get(path).json()['revision']})
        assert response.status_code == 200, response.text
        saved = response.json()['history'][-1]
        assert saved['content'] == 'Synthetic fragment 1. Synthetic fragment 2. Synthetic fragment 3. '
        assert saved['truncated'] is True
        assert len(sent) == 3


def test_shared_chat_model_settings_persist():
    with TestClient(app) as client:
        response = client.patch('/api/settings', json={'assistant_model': 'synthetic-shared-model'})
        assert response.status_code == 200, response.text
        assert client.get('/api/settings').json()['assistant_model'] == 'synthetic-shared-model'


def test_failed_continuation_preserves_partial_reply(tmp_path, monkeypatch):
    sent = []
    async def reply(self, url, **kwargs):
        sent.append(copy.deepcopy(kwargs['json']))
        if len(sent) == 1:
            return httpx.Response(200, request=httpx.Request('POST', url), json={'choices': [{
                'message': {'content': 'Synthetic partial answer worth keeping.'}, 'finish_reason': 'length'}]})
        return httpx.Response(503, request=httpx.Request('POST', url), text='SECRET_PROVIDER_ERROR')
    with TestClient(app) as client:
        _, path = setup(client, tmp_path, monkeypatch)
        monkeypatch.setattr(httpx.AsyncClient, 'post', reply)
        response = client.post(path, json={'model': 'synthetic', 'question': 'Explain the code in detail',
                                          'revision': client.get(path).json()['revision']})
        assert response.status_code == 200, response.text
        saved = response.json()['history'][-1]
        assert saved['content'] == 'Synthetic partial answer worth keeping.'
        assert saved['truncated'] is True
        assert len(sent) == 2
        assert 'SECRET_PROVIDER_ERROR' not in response.text
        assert client.get(path).json()['history'][-1]['content'] == saved['content']
