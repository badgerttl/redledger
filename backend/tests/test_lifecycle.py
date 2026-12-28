from backend.tests.client import TestClient
from backend.main import app


def test_remediation_history_validation_and_partial_updates():
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic lifecycle'}).json()['id']
        created = client.post(f'/api/engagements/{eid}/findings', json={'title': 'Synthetic lifecycle finding', 'remediation_owner': 'Synthetic team', 'due_date': '2027-01-12'})
        assert created.status_code == 201, created.text
        fid = created.json()['id']
        root = f'/api/findings/{fid}'
        updated = client.patch(root, json={'status': 'remediated', 'ticket_reference': 'SYNTH-42', 'retest_date': '2027-01-10', 'retest_result': 'passed', 'verification_notes': 'Synthetic verification'})
        assert updated.status_code == 200, updated.text
        assert updated.json()['remediation_owner'] == 'Synthetic team'
        assert updated.json()['due_date'] == '2027-01-12'
        history = client.get(root + '/history').json()
        assert len(history) == 2
        assert history[0]['changes']['status'] == {'before': 'draft', 'after': 'remediated'}
        assert history[0]['actor_id'] is not None
        assert client.patch(root, json={'description': 'Unrelated edit'}).status_code == 200
        assert len(client.get(root + '/history').json()) == 2
        for invalid in ({'due_date': 'tomorrow'}, {'retest_result': 'magic'}, {'disposition': 'unknown'}):
            assert client.patch(root, json=invalid).status_code == 422
        assert client.patch(root + '/history', json={}).status_code == 405
        assert client.delete(f'/api/engagements/{eid}').status_code == 204


def test_verification_evidence_boundaries_and_read_only_history():
    import io
    import uuid
    from PIL import Image
    from fastapi.testclient import TestClient as AnonymousClient
    with TestClient(app) as admin, AnonymousClient(app) as viewer:
        eid = admin.post('/api/engagements', json={'name': 'Synthetic verification'}).json()['id']
        other = admin.post('/api/engagements', json={'name': 'Synthetic separate engagement'}).json()['id']
        fid = admin.post(f'/api/engagements/{eid}/findings', json={'title': 'Synthetic retest'}).json()['id']
        other_fid = admin.post(f'/api/engagements/{other}/findings', json={'title': 'Synthetic unrelated'}).json()['id']
        image = io.BytesIO()
        Image.new('RGB', (12, 12), 'white').save(image, format='PNG')
        evidence = admin.post(f'/api/findings/{fid}/screenshots', files={'file': ('synthetic.png', image.getvalue(), 'image/png')}).json()['id']
        root = f'/api/findings/{fid}'
        assert admin.patch(root, json={'verification_evidence_ids': [evidence], 'retest_result': 'passed'}).status_code == 200
        assert admin.patch(f'/api/findings/{other_fid}', json={'verification_evidence_ids': [evidence]}).status_code == 422
        assert admin.delete(f'/api/screenshots/{evidence}').status_code == 204
        assert admin.get(f'/api/screenshots/{evidence}/file').status_code == 200
        assert admin.get(root).json()['verification_evidence_ids'] == [evidence]
        username = 'synthetic_viewer_' + uuid.uuid4().hex[:8]
        user = admin.post('/api/auth/users', json={'username': username, 'password': 'Synthetic-viewer-password-2026'}).json()
        admin.put(f'/api/auth/engagements/{eid}/members', json={'user_id': user['id'], 'role': 'viewer'})
        login = viewer.post('/api/auth/login', json={'username': username, 'password': 'Synthetic-viewer-password-2026'})
        viewer.headers['X-CSRF-Token'] = login.json()['csrf_token']
        assert viewer.get(root + '/history').status_code == 200
        assert viewer.patch(root, json={'status': 'remediated'}).status_code == 403
        assert viewer.get(f'/api/findings/{other_fid}/history').status_code == 404
        assert admin.delete(f'/api/engagements/{eid}').status_code == 204
        assert admin.delete(f'/api/engagements/{other}').status_code == 204
