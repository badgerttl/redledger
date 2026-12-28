import json
import httpx

from backend.database import SessionLocal
from backend.main import app
from backend.models import SemgrepScan
from backend.semgrep_runner import store_results
from backend.tests.client import TestClient


def test_scan_errors_are_bounded_scoped_and_sanitized():
    with TestClient(app) as client:
        eid, other = [client.post('/api/engagements', json={'name': name}).json()['id']
                      for name in ('Synthetic diagnostic', 'Other synthetic')]
        with SessionLocal() as db:
            row = SemgrepScan(engagement_id=eid, repository='fixture', status='running')
            db.add(row)
            db.commit()
            sid = row.id
        errors = [{'type': ['PartialParsing', ['PRIVATE']], 'message': 'PRIVATE',
                   'spans': [{'file': 'example.txt', 'start': {'line': 12, 'col': 7}}]},
                  {'type': 'PRIVATE', 'path': '/host/PRIVATE'}] + [{'type': 'Timeout'}] * 500
        store_results(sid, {'errors': errors, 'results': [], 'paths': {'scanned': ['example.txt']}}, 'a'*64, 0,
                      diagnostics={'copied': ['example.txt'], 'reasons': {}, 'details': [], 'truncated': False},
                      profile_info={'rules_sha256': 'b'*64, 'rule_count': 1})
        root = f'/api/engagements/{eid}/semgrep/scans'
        summary = client.get(root).json()[0]
        assert summary['has_diagnostics'] and 'diagnostics' not in summary
        data = client.get(f'{root}/{sid}/diagnostics').json()
        assert 'PRIVATE' not in json.dumps(data)
        assert data['counts'] == {'PartialParsing': 1, 'Other': 1, 'Timeout': 500}
        assert data['truncated'] and len(data['items']) == 500
        assert data['items'][0]['line'] == 12 and data['items'][0]['path'] == 'example.txt'
        assert client.get(f'/api/engagements/{other}/semgrep/scans/{sid}/diagnostics').status_code == 422


def test_remediation_is_explicit_scoped_and_freeform(monkeypatch):
    sent = []
    async def reply(self, url, **kwargs):
        sent.append(kwargs['json'])
        return httpx.Response(200, request=httpx.Request('POST', url),
                              json={'choices': [{'message': {'content': 'Synthetic guidance'}}]})
    with TestClient(app) as client:
        monkeypatch.setattr(httpx.AsyncClient, 'post', reply)
        monkeypatch.setenv('LLM_PROXY_URL', 'http://synthetic.invalid')
        eid, other = [client.post('/api/engagements', json={'name': name}).json()['id']
                      for name in ('Synthetic discussion', 'Another synthetic')]
        root = f'/api/engagements/{eid}/semgrep'
        result = client.post(root+'/bulk', json=[{'cwe':'CWE-123 PRIVATE', 'lines':'PRIVATE',
                                                  'path':'PRIVATE', 'message':'PRIVATE'}]).json()[0]
        path = root + f"/{result['id']}/remediation"
        assert client.get(f"/api/engagements/{other}/semgrep/{result['id']}/remediation").status_code == 422
        body = {'model':'synthetic', 'revision':client.get(path).json()['revision'], 'question':'Explain the affected endpoint in my own words', 'consent': True,
                'context_revision':client.post(path+'/context', json={}).json()['context_revision']}
        monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'false')
        assert client.post(path, json=body).status_code == 403
        monkeypatch.setenv('REDLEDGER_AI_ENABLED', 'true')
        assert client.post(path, json={**body, 'consent': False}).status_code == 403
        assert not sent
        first = client.post(path, json=body)
        assert first.status_code == 200, first.text
        assert client.post(path, json=body).status_code == 409
        body.update(revision=first.json()['revision'], question='What would a regression test assert?')
        assert client.post(path, json=body).status_code == 200
        assert len(sent) == 2
        assert sent[0]['messages'][-1]['content'] == 'Explain the affected endpoint in my own words'
        assert 'PRIVATE' in sent[0]['messages'][1]['content']
        assert sent[-1]['messages'][-2]['content'] == 'Synthetic guidance'
        assert len(client.get(path).json()['history']) == 4
        assert 'Synthetic guidance' not in client.get(root).text
        assert client.delete(path).json()['history'] == []
        assert len(client.get(root).json()) == 1
