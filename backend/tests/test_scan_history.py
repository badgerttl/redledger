from uuid import uuid4

from fastapi.testclient import TestClient as MemberClient

from backend.database import SessionLocal
from backend.main import app
from backend.models import SemgrepScan, SemgrepResult
from backend.tests.client import TestClient


def test_history_deletion_is_scoped_and_preserves_results_and_files(tmp_path, monkeypatch):
    monkeypatch.setenv('SCAN_DIR', str(tmp_path))
    source = tmp_path / 'synthetic' / 'notes.txt'
    source.parent.mkdir()
    source.write_text('Synthetic fixture')
    with TestClient(app) as client:
        eid, other = [client.post('/api/engagements', json={'name': name}).json()['id']
                      for name in ('Synthetic history', 'Other synthetic history')]
        root = f'/api/engagements/{eid}/semgrep/scans'
        with SessionLocal() as db:
            for state in ['completed', 'partial', 'failed', 'cancelled', 'interrupted', 'queued', 'running']:
                db.add(SemgrepScan(engagement_id=eid, repository='synthetic', status=state))
            db.add(SemgrepScan(engagement_id=other, repository='other', status='completed'))
            db.add(SemgrepResult(engagement_id=eid, check_id='synthetic-retained'))
            db.commit()
        entries = {row['status']: row['id'] for row in client.get(root).json()}
        item = root + '/' + str(entries['partial'])
        other_root = f'/api/engagements/{other}/semgrep/scans'
        assert client.delete(other_root + '/' + str(entries['partial'])).status_code == 422
        credentials = {'username': 'history_' + uuid4().hex[:10], 'password': 'Synthetic-history-test-2026'}
        uid = client.post('/api/auth/users', json=credentials).json()['id']
        client.put(f'/api/auth/engagements/{eid}/members', json={'user_id': uid, 'role': 'editor'})
        member = MemberClient(app)
        member.headers['X-CSRF-Token'] = member.post('/api/auth/login', json=credentials).json()['csrf_token']
        assert member.delete(item).status_code == 403
        assert member.delete(root).status_code == 403
        member.close()
        assert client.delete(root + '/' + str(entries['running'])).status_code == 409
        assert client.delete(item).status_code == 204
        assert len(client.get(root).json()) == 6
        assert client.delete(root).json() == {'deleted': 4}
        assert {row['status'] for row in client.get(root).json()} == {'queued', 'running'}
        assert len(client.get(other_root).json()) == 1
        assert client.get(f'/api/engagements/{eid}/semgrep').json()[0]['check_id'] == 'synthetic-retained'
        assert source.read_text() == 'Synthetic fixture'
