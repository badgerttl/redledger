"""Authenticated integration coverage for engagement-aware assistant lookups."""
import copy
from contextlib import asynccontextmanager
import json
import uuid

import httpx
from fastapi.testclient import TestClient as AnonymousClient
from backend.main import app
from backend.tests.client import TestClient

SECRET = 'SYNTHETIC_CREDENTIAL_VALUE_MUST_NOT_LEAVE'
OTHER = 'SYNTHETIC_OTHER_ENGAGEMENT_MUST_NOT_LEAVE'
OTHER_CHAT = 'SYNTHETIC_UNRELATED_CONVERSATION_MUST_NOT_LEAVE'
CREDENTIAL_NOTE = 'SYNTHETIC_CREDENTIAL_PRIVATE_NOTE_MUST_NOT_LEAVE'


def post(client, path, data):
    response = client.post('/api' + path, json=data)
    assert response.is_success, response.text
    return response.json()


def fixture(client, monkeypatch):
    monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'true')
    monkeypatch.setenv('LLM_PROXY_URL', 'http://synthetic.invalid')
    eid = post(client, '/engagements', {'name': 'Synthetic assistant context'})['id']
    other = post(client, '/engagements', {'name': 'Synthetic separate engagement'})['id']
    scope = client.put(f'/api/engagements/{eid}/scope', json={'in_scope': 'SYNTHETIC_SCOPE example.invalid', 'out_scope': 'Excluded synthetic production'}).json()
    xml = b'<nmaprun><host><address addr="192.0.2.25" addrtype="ipv4"/><hostnames><hostname name="synthetic-context.invalid"/></hostnames><ports><port protocol="tcp" portid="443"><state state="open"/><service name="https"/></port></ports></host></nmaprun>'
    imported = client.post(f'/api/engagements/{eid}/import/nmap', files={'file': ('synthetic.xml', xml, 'application/xml')})
    assert imported.status_code == 201, imported.text
    asset = imported.json()['assets'][0]
    nmap = client.get(f'/api/engagements/{eid}/tool-output').json()[0]
    finding = post(client, f'/engagements/{eid}/findings', {'title': 'SYNTHETIC_FINDING', 'description': 'Synthetic finding details', 'severity': 'High', 'asset_ids': [asset['id']]})
    semgrep = post(client, f'/engagements/{eid}/semgrep/bulk', [{'path': 'synthetic/routes.ts', 'line': 7, 'message': 'SYNTHETIC_SEMGREP_RESULT', 'lines': 'export const synthetic = true;', 'cwe': 'CWE-20'}])[0]
    note = post(client, f'/assets/{asset["id"]}/notes', {'body': 'SYNTHETIC_ASSET_NOTE'})
    finding_note = post(client, f'/findings/{finding["id"]}/notes', {'body': 'SYNTHETIC_FINDING_NOTE'})
    engagement_note = post(client, f'/engagements/{eid}/notes', {'body': 'SYNTHETIC_ENGAGEMENT_NOTE'})
    review = post(client, f'/code-scanner/results/{eid}', {'filename': 'synthetic/review.ts', 'content': 'SYNTHETIC_CODE_REVIEW_RESULT'})
    credential = post(client, f'/engagements/{eid}/credentials', {'username': 'synthetic-user', 'secret': SECRET, 'notes': CREDENTIAL_NOTE})
    foreign = post(client, f'/engagements/{other}/findings', {'title': OTHER})
    thread = post(client, f'/chat/engagement/{eid}/threads', {'title': 'Synthetic requested topic'})['id']
    unrelated = post(client, f'/chat/engagement/{eid}/threads', {'title': 'Synthetic unrelated topic'})['id']
    post(client, f'/chat/engagement/{eid}/threads/{unrelated}/messages', [{'role': 'user', 'content': OTHER_CHAT}])
    return dict(eid=eid, other=other, thread=thread, scope=scope, asset=asset, nmap=nmap, finding=finding,
                semgrep=semgrep, note=note, finding_note=finding_note, engagement_note=engagement_note,
                review=review, credential=credential, foreign=foreign)


def body(thread=None):
    result = {'model': 'synthetic-model', 'messages': [{'role': 'user', 'content': 'Summarize scope, findings and uploaded Nmap results.'}], 'stream': True}
    if thread:
        result['thread_id'] = thread
    return result


def endpoint(data):
    return f'/api/assistant/engagements/{data["eid"]}/chat'


def provider(monkeypatch, rounds, answer='Synthetic grounded answer.', fail_status=None):
    sent = []
    @asynccontextmanager
    async def stream(self, method, url, **kwargs):
        sent.append(copy.deepcopy(kwargs['json']))
        assert kwargs['json']['stream'] is True
        if fail_status:
            yield httpx.Response(fail_status, request=httpx.Request(method, url), text='SYNTHETIC_PROVIDER_TOKEN_MUST_NOT_LEAVE tools unsupported')
            return
        index = len(sent) - 1
        if index < len(rounds):
            calls = [{'index': i, 'id': f'lookup-{index}-{i}', 'type': 'function',
                      'function': {'name': name, 'arguments': json.dumps(args)}} for i, (name, args) in enumerate(rounds[index])]
            first, last = [], []
            for call in calls:
                encoded = call['function']['arguments']
                middle = len(encoded) // 2
                first.append({**call, 'function': {**call['function'], 'arguments': encoded[:middle]}})
                last.append({'index': call['index'], 'function': {'arguments': encoded[middle:]}})
            chunks = [{'choices': [{'delta': {'tool_calls': first}, 'finish_reason': None}]},
                      {'choices': [{'delta': {'tool_calls': last}, 'finish_reason': None}]},
                      {'choices': [{'delta': {}, 'finish_reason': 'tool_calls'}]}]
        else:
            chunks = [{'choices': [{'delta': {'content': answer}, 'finish_reason': None}]},
                      {'choices': [{'delta': {}, 'finish_reason': 'stop'}]}]
        text = ''.join('data: ' + json.dumps(chunk) + '\n\n' for chunk in chunks) + 'data: [DONE]\n\n'
        yield httpx.Response(200, request=httpx.Request(method, url), text=text)
    monkeypatch.setattr(httpx.AsyncClient, 'stream', stream)
    return sent


def tool_results(payload):
    return [json.loads(message['content']) for message in payload['messages'] if message['role'] == 'tool']


def test_assistant_reads_scoped_findings_nmap_scope_and_notes(monkeypatch):
    with TestClient(app) as client:
        data = fixture(client, monkeypatch)
        rounds = [
            [('list_records', {'category': category}) for category in ('findings', 'semgrep_results', 'tool_outputs', 'scope')],
            [('read_record', {'category': category, 'id': data[key]['id']}) for category, key in
             [('findings', 'finding'), ('semgrep_results', 'semgrep'), ('tool_outputs', 'nmap'), ('scope', 'scope')]],
            [('read_record', {'category': category, 'id': data[key]['id']}) for category, key in
             [('assets', 'asset'), ('asset_notes', 'note'), ('finding_notes', 'finding_note'), ('engagement_notes', 'engagement_note')]],
            [('read_record', {'category': 'code_review_results', 'id': data['review']['id']}),
             ('read_record', {'category': 'credential_metadata', 'id': data['credential']['id']}),
             ('read_record', {'category': 'findings', 'id': data['foreign']['id']})],
        ]
        sent = provider(monkeypatch, rounds)
        response = client.post(endpoint(data), json=body(data['thread']))
        assert response.status_code == 200, response.text
        assert 'Synthetic grounded answer.' in response.text
        assert len(sent) == 5
        shared = json.dumps(sent)
        for token in (SECRET, OTHER, OTHER_CHAT, CREDENTIAL_NOTE, 'fernet:v1:'):
            assert token not in shared, token
        for token in ('SYNTHETIC_FINDING', 'SYNTHETIC_SEMGREP_RESULT', 'SYNTHETIC_SCOPE', 'SYNTHETIC_ASSET_NOTE',
                      'SYNTHETIC_FINDING_NOTE', 'SYNTHETIC_ENGAGEMENT_NOTE', 'SYNTHETIC_CODE_REVIEW_RESULT', '443/tcp', '<nmaprun>'):
            assert token in shared, token
        assert 'SYNTHETIC_FINDING_NOTE' not in json.dumps(sent[0]), 'Full engagement text must be looked up rather than dumped upfront'
        results = tool_results(sent[-1])
        assert results[-1].get('error'), 'Foreign IDs must fail closed even for administrator requests'
        readable = [result for result in results if 'citation' in result]
        assert readable and all(result['citation']['url'] == f'/e/{data["eid"]}' or result['citation']['url'].startswith(f'/e/{data["eid"]}/') for result in readable)


def test_assistant_lookup_paginates_lists_and_large_imports(monkeypatch):
    with TestClient(app) as client:
        data = fixture(client, monkeypatch)
        for suffix in ('first', 'second', 'third'):
            post(client, f'/engagements/{data["eid"]}/findings', {'title': 'SYNTHETIC_PAGE_MATCH ' + suffix})
        output = post(client, f'/engagements/{data["eid"]}/tool-output', {'tool_name': 'synthetic-import', 'content': 'HEADER' + 'x' * 18000 + 'SYNTHETIC_IMPORT_TAIL'})
        rounds = [
            [('search_records', {'query': 'SYNTHETIC_PAGE_MATCH', 'category': 'findings', 'limit': 1}),
             ('read_record', {'category': 'tool_outputs', 'id': output['id'], 'limit': 1000})],
            [('search_records', {'query': 'SYNTHETIC_PAGE_MATCH', 'category': 'findings', 'limit': 1, 'offset': 1}),
             ('read_record', {'category': 'tool_outputs', 'id': output['id'], 'offset': 17000, 'limit': 4000})],
        ]
        sent = provider(monkeypatch, rounds, answer='Synthetic paginated answer.')
        response = client.post(endpoint(data), json=body(data['thread']))
        assert response.status_code == 200, response.text
        assert 'Synthetic paginated answer.' in response.text
        first, first_read = tool_results(sent[1])
        assert first['total'] == 3 and first['next_offset'] == 1 and len(first['records']) == 1
        assert first_read['next_offset'] == 1000 and first_read['total_chars'] > 18000
        assert 'SYNTHETIC_IMPORT_TAIL' not in first_read['content']
        results = tool_results(sent[-1])
        assert results[2]['records'][0]['id'] != first['records'][0]['id']
        assert 'SYNTHETIC_IMPORT_TAIL' in results[3]['content']


def test_assistant_membership_thread_boundaries_and_ai_opt_in(monkeypatch):
    with TestClient(app) as admin, AnonymousClient(app) as member:
        data = fixture(admin, monkeypatch)
        sent = provider(monkeypatch, [], answer='Synthetic authorized answer.')
        username = 'synthetic_' + uuid.uuid4().hex[:8]
        password = 'Synthetic-member-password-2026'
        uid = post(admin, '/auth/users', {'username': username, 'password': password})['id']
        login = member.post('/api/auth/login', json={'username': username, 'password': password})
        member.headers['X-CSRF-Token'] = login.json()['csrf_token']
        assert member.post(endpoint(data), json=body(data['thread'])).status_code == 404
        admin.put(f'/api/auth/engagements/{data["eid"]}/members', json={'user_id': uid, 'role': 'viewer'})
        assert member.post(endpoint(data), json=body(data['thread'])).status_code == 403
        admin.put(f'/api/auth/engagements/{data["eid"]}/members', json={'user_id': uid, 'role': 'editor'})
        other_thread = post(admin, f'/chat/engagement/{data["other"]}/threads', {})['id']
        assert member.post(endpoint(data), json=body(other_thread)).status_code == 404
        monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'false')
        assert member.post(endpoint(data), json=body(data['thread'])).status_code == 503
        assert not sent
        monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'true')
        response = member.post(endpoint(data), json=body(data['thread']))
        assert response.status_code == 200 and 'Synthetic authorized answer.' in response.text
        assert len(sent) == 1


def test_provider_failure_is_explicit_and_never_exposes_error_body(monkeypatch):
    with TestClient(app) as client:
        data = fixture(client, monkeypatch)
        sent = provider(monkeypatch, [], fail_status=400)
        response = client.post(endpoint(data), json=body(data['thread']))
        assert response.status_code in {200, 502}, response.text
        assert 'SYNTHETIC_PROVIDER_TOKEN_MUST_NOT_LEAVE' not in response.text
        assert 'error' in response.text.lower()
        assert len(sent) == 1
        assert client.get(f'/api/chat/engagement/{data["eid"]}/threads/{data["thread"]}/messages').json() == []


def test_large_conversation_reserves_context_without_erasing_saved_history(monkeypatch):
    with TestClient(app) as client:
        data = fixture(client, monkeypatch)
        history = [{'role': 'user' if index % 2 == 0 else 'assistant',
                    'content': f'SYNTHETIC_HISTORY_{index:02d}_' + 'x' * 9000} for index in range(20)]
        chat_path = f'/chat/engagement/{data["eid"]}/threads/{data["thread"]}/messages'
        post(client, chat_path, history)
        sent = provider(monkeypatch, [], answer='Synthetic context-window answer.')
        payload = body(data['thread'])
        payload['messages'] = [*history, {'role': 'user', 'content': 'SYNTHETIC_LATEST_QUESTION: summarize the findings.'}]
        response = client.post(endpoint(data), json=payload)
        assert response.status_code == 200, response.text
        assert 'Synthetic context-window answer.' in response.text
        assert 'context_notice' in response.text
        shared = json.dumps(sent[0]['messages'])
        assert 'SYNTHETIC_HISTORY_00_' not in shared
        assert 'SYNTHETIC_LATEST_QUESTION' in shared
        retained = client.get('/api' + chat_path).json()
        assert len(retained) == len(history)
        assert retained[0]['content'] == history[0]['content']


def test_scoped_assistant_traces_only_associated_repository_source(tmp_path, monkeypatch):
    from backend.database import SessionLocal
    from backend.models import SemgrepScan
    with TestClient(app) as client:
        monkeypatch.setenv('SCAN_DIR', str(tmp_path))
        data = fixture(client, monkeypatch)
        for repository, contents in [
            ('associated-fixture', {'routes/profile.ts': 'export function profile() { return "synthetic"; }',
                                    'server.ts': 'import { profile } from "./routes/profile";\napp.get("/synthetic/profile", profile);',
                                    '.env': 'TOKEN=SYNTHETIC_SOURCE_SECRET_MUST_NOT_LEAVE'}),
            ('foreign-fixture', {'private.ts': 'SYNTHETIC_FOREIGN_SOURCE_MUST_NOT_LEAVE'})]:
            uploaded = client.post('/api/code-scanner/upload-directory',
                data={'paths_json': json.dumps([repository + '/' + path for path in contents])},
                files=[('files', (path.rsplit('/', 1)[-1], value)) for path, value in contents.items()])
            assert uploaded.status_code == 200, uploaded.text
        with SessionLocal() as db:
            db.add_all([SemgrepScan(engagement_id=data['eid'], repository='associated-fixture', status='completed'),
                        SemgrepScan(engagement_id=data['other'], repository='foreign-fixture', status='completed')])
            db.commit()
        rounds = [[('list_source_files', {})],
                  [('list_source_files', {'repository': 'associated-fixture'}),
                   ('search_source', {'repository': 'associated-fixture', 'query': 'profile'})],
                  [('read_source_file', {'repository': 'associated-fixture', 'path': 'server.ts'}),
                   ('read_source_file', {'repository': 'foreign-fixture', 'path': 'private.ts'})]]
        sent = provider(monkeypatch, rounds, answer='Synthetic route is GET /synthetic/profile, registered in server.ts:2.')
        response = client.post(endpoint(data), json=body(data['thread']))
        assert response.status_code == 200, response.text
        assert 'GET /synthetic/profile' in response.text
        assert len(sent) == 4
        assert 'app.get' not in json.dumps(sent[0])
        shared = json.dumps(sent)
        assert 'app.get' in shared
        assert 'SYNTHETIC_FOREIGN_SOURCE_MUST_NOT_LEAVE' not in shared
        assert 'SYNTHETIC_SOURCE_SECRET_MUST_NOT_LEAVE' not in shared
        results = tool_results(sent[-1])
        assert results[0]['repositories'] == [{'repository': 'associated-fixture', 'associated_by': ['Semgrep scan']}]
        assert results[1]['eligible_files'] == 2
        assert 'server.ts' in json.dumps(results[2])
        assert '2: app.get' in results[3]['text']
        assert len(results[3]['source_sha256']) == 64
        assert results[4].get('error')


def test_malformed_provider_stream_returns_safe_error(monkeypatch):
    @asynccontextmanager
    async def malformed(self, method, url, **kwargs):
        yield httpx.Response(200, request=httpx.Request(method, url), text='data: SYNTHETIC_MALFORMED_PROVIDER_SECRET\n\n')
    with TestClient(app) as client:
        data = fixture(client, monkeypatch)
        monkeypatch.setattr(httpx.AsyncClient, 'stream', malformed)
        response = client.post(endpoint(data), json=body(data['thread']))
        assert response.status_code == 200
        assert 'error' in response.text
        assert 'SYNTHETIC_MALFORMED_PROVIDER_SECRET' not in response.text
        assert client.get(f'/api/chat/engagement/{data["eid"]}/threads/{data["thread"]}/messages').json() == []


def test_sql_question_accepts_more_than_four_parallel_record_lookups(monkeypatch):
    with TestClient(app) as client:
        data = fixture(client, monkeypatch)
        calls = [('read_record', {'category': category, 'id': data[key]['id']}) for category, key in
                 [('semgrep_results', 'semgrep'), ('findings', 'finding'), ('scope', 'scope'),
                  ('assets', 'asset'), ('tool_outputs', 'nmap'), ('code_review_results', 'review')]]
        sent = provider(monkeypatch, [calls], answer='Synthetic SQL findings were read successfully.')
        payload = body(data['thread'])
        payload['messages'] = [{'role': 'user', 'content': 'What are the semgrep sql findings?'}]
        response = client.post(endpoint(data), json=payload)
        assert 'Synthetic SQL findings were read successfully.' in response.text, response.text
        assert len(sent) == 2
        assert len(tool_results(sent[1])) == 6


def test_larger_batch_keeps_total_lookup_budget(monkeypatch):
    import backend.engagement_chat as chat
    with TestClient(app) as client:
        data = fixture(client, monkeypatch)
        lookups = []
        original = chat.run_lookup
        def counted(*args):
            lookups.append(args[-2])
            return original(*args)
        monkeypatch.setattr(chat, 'run_lookup', counted)
        calls = [('read_record', {'category': 'scope', 'id': data['scope']['id']})] * 60
        sent = provider(monkeypatch, [calls], answer='Synthetic bounded lookup answer.')
        response = client.post(endpoint(data), json=body(data['thread']))
        assert 'Synthetic bounded lookup answer.' in response.text, response.text
        assert len(lookups) == 48
        results = tool_results(sent[1])
        assert len(results) == 60 and sum('error' in result for result in results) == 12
        assert 'tools' not in sent[1], 'Exhausted lookup budget must request a final answer'


def test_provider_error_codes_are_actionable_and_content_free(monkeypatch, caplog):
    with TestClient(app) as client:
        data = fixture(client, monkeypatch)
        for mode, expected in [('timeout', 'provider_timeout'), ('empty', 'provider_empty_reply'), ('malformed', 'provider_invalid_json')]:
            @asynccontextmanager
            async def broken(self, method, url, **kwargs):
                if mode == 'timeout':
                    raise httpx.ReadTimeout('SYNTHETIC_PRIVATE_PROVIDER_DETAIL')
                payload = 'data: SYNTHETIC_PRIVATE_PROVIDER_DETAIL\n\n' if mode == 'malformed' else 'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n'
                yield httpx.Response(200, request=httpx.Request(method, url), text=payload)
            monkeypatch.setattr(httpx.AsyncClient, 'stream', broken)
            response = client.post(endpoint(data), json=body(data['thread']))
            assert expected in response.text, response.text
            assert 'SYNTHETIC_PRIVATE_PROVIDER_DETAIL' not in response.text
            assert 'SYNTHETIC_PRIVATE_PROVIDER_DETAIL' not in caplog.text
