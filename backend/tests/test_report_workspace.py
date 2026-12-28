"""Synthetic report workspace regressions through the authenticated app."""
import io
import json
import os
import uuid
from fastapi.testclient import TestClient as AnonymousClient
from pypdf import PdfReader
from backend.tests.client import TestClient
from backend.main import app
from backend.database import SessionLocal
from backend.models import ReportRevision


def text_formats(client, root, revision):
    for fmt in ('md', 'html', 'pdf'):
        response = client.get(root + '/download', params={'format': fmt, 'revision_id': revision})
        assert response.status_code == 200, response.text
        yield '\n'.join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages) if fmt == 'pdf' else response.text


def test_report_audience_templates_and_frozen_branding():
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic audience'}).json()['id']
        root = f'/api/engagements/{eid}/report'
        fid = client.post(f'/api/engagements/{eid}/findings', json={'title': 'Synthetic headline', 'description': 'TECHNICAL_ONLY_MARKER', 'impact': 'SYNTHETIC_IMPACT', 'remediation': 'SYNTHETIC_REMEDIATION'}).json()['id']
        assert client.post(f'/api/findings/{fid}/notes', json={'body': 'PRIVATE_FINDING_MARKER'}).status_code == 201
        assert client.post(f'/api/engagements/{eid}/notes', json={'body': 'PRIVATE_ENGAGEMENT_MARKER'}).status_code == 201
        assert client.post(root, json={'include_internal_notes': True}).status_code == 422
        assert client.post(root, json={'branding': {'accent': 'red; background:url(https://invalid.test)'}}).status_code == 422
        options = {'template': 'executive', 'branding': {'organization': 'SYNTHETIC_BRANDING', 'footer': 'SYNTHETIC_FOOTER'}}
        revision = client.post(root, json=options).json()['revision_id']
        before = client.get(root + '/download', params={'format': 'pdf', 'revision_id': revision}).content
        for rendered in text_formats(client, root, revision):
            for marker in ('SYNTHETIC_BRANDING', 'SYNTHETIC_IMPACT', 'SYNTHETIC_REMEDIATION', 'SYNTHETIC_FOOTER'):
                assert marker in rendered
            for marker in ('PRIVATE_FINDING_MARKER', 'PRIVATE_ENGAGEMENT_MARKER', 'TECHNICAL_ONLY_MARKER'):
                assert marker not in rendered
        internal = client.post(root, json={'audience': 'internal', 'include_internal_notes': True}).json()['revision_id']
        for rendered in text_formats(client, root, internal):
            assert 'PRIVATE_FINDING_MARKER' in rendered
            assert 'PRIVATE_ENGAGEMENT_MARKER' in rendered
            assert 'TECHNICAL_ONLY_MARKER' in rendered
        assert client.get(root + '/download', params={'format': 'pdf', 'revision_id': revision}).content == before
        history = client.get(root + '/revisions').json()
        assert len(history) == 2
        assert history[1]['options']['template'] == 'executive'
        assert 'PRIVATE_FINDING_MARKER' not in json.dumps(history)
        readiness = client.post(root + '/readiness', json={'excluded_finding_ids': [fid]}).json()
        assert readiness['selected_findings'] == 0 and readiness['can_generate']
        assert all(c['passed'] for c in readiness['checks'] if c['key'] in {'findings', 'status'})


def test_independent_review_is_authorized_append_only_and_keeps_artifacts():
    with TestClient(app) as admin, AnonymousClient(app) as member:
        eid = admin.post('/api/engagements', json={'name': 'Synthetic review'}).json()['id']
        other = admin.post('/api/engagements', json={'name': 'Synthetic other review'}).json()['id']
        root = f'/api/engagements/{eid}/report'
        revision = admin.post(root, json={}).json()['revision_id']
        original = admin.get(root + '/download', params={'format': 'pdf', 'revision_id': revision}).content
        endpoint = root + f'/revisions/{revision}/reviews'
        assert admin.post(endpoint, json={'decision': 'approved'}).status_code == 409
        username = 'synthetic_reviewer_' + uuid.uuid4().hex[:8]
        password = 'Synthetic-reviewer-password-2026'
        user = admin.post('/api/auth/users', json={'username': username, 'password': password}).json()
        admin.put(f'/api/auth/engagements/{eid}/members', json={'user_id': user['id'], 'role': 'viewer'})
        login = member.post('/api/auth/login', json={'username': username, 'password': password})
        member.headers['X-CSRF-Token'] = login.json()['csrf_token']
        assert member.post(endpoint, json={'decision': 'approved'}).status_code == 403
        admin.put(f'/api/auth/engagements/{eid}/members', json={'user_id': user['id'], 'role': 'editor'})
        assert member.post(f'/api/engagements/{other}/report/revisions/{revision}/reviews', json={'decision': 'approved'}).status_code == 404
        for decision in ('changes_requested', 'approved'):
            response = member.post(endpoint, json={'decision': decision, 'comment': 'Synthetic review comment'})
            assert response.status_code == 201, response.text
            assert response.json()['reviewer_id'] == user['id']
        assert len(admin.get(root + '/revisions').json()[0]['reviews']) == 2
        assert admin.get(root + '/download', params={'format': 'pdf', 'revision_id': revision}).content == original
        assert admin.delete(f'/api/engagements/{eid}').status_code == 204


def test_client_reports_prefer_redacted_evidence_and_check_integrity():
    from PIL import Image
    from pathlib import Path
    from backend.models import Screenshot
    image = io.BytesIO()
    Image.new('RGB', (12, 12), 'red').save(image, format='PNG')
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic redacted report'}).json()['id']
        fid = client.post(f'/api/engagements/{eid}/findings', json={'title': 'Synthetic evidence finding'}).json()['id']
        root = f'/api/engagements/{eid}/report'
        original = client.post(f'/api/findings/{fid}/screenshots', files={'file': ('synthetic-original.png', image.getvalue(), 'image/png')}).json()['id']
        derivative_response = client.post(f'/api/screenshots/{original}/redactions', json={'rectangles': [[0, 0, 12, 12]]})
        assert derivative_response.status_code == 201, derivative_response.text
        first_derivative = derivative_response.json()['id']
        derivative = client.post(f'/api/screenshots/{first_derivative}/redactions', json={'rectangles': [[1, 1, 10, 10]]}).json()['id']
        revision = client.post(root, json={}).json()['revision_id']
        with SessionLocal() as db:
            snapshot = json.loads(db.get(ReportRevision, revision).snapshot_json)
            assert snapshot['selected_evidence_ids'] == [derivative]
            assert snapshot['findings'][0]['screenshots'][0]['original_id'] == original
        original_revision = client.post(root, json={'selected_evidence_ids': [original]}).json()['revision_id']
        with SessionLocal() as db:
            snapshot = json.loads(db.get(ReportRevision, original_revision).snapshot_json)
            assert snapshot['selected_evidence_ids'] == [original]
            path = Path(db.get(Screenshot, derivative).file_path)
        path.write_bytes(b'Synthetic corrupt derivative')
        readiness = client.post(root + '/readiness', json={}).json()
        assert not readiness['can_generate']
        assert client.post(root, json={}).status_code == 409
        assert client.post(root, json={'include_evidence': False}).status_code == 200
        assert client.get(root + '/download', params={'format': 'pdf', 'revision_id': revision}).status_code == 200


def test_legacy_get_preview_requires_csrf_before_generating():
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic GET preview boundary'}).json()['id']
        fid = client.post(f'/api/engagements/{eid}/findings', json={'title': 'Synthetic CSRF finding'}).json()['id']
        root = f'/api/engagements/{eid}/report'
        csrf = client.headers.pop('X-CSRF-Token')
        for suffix in ('/preview', f'/preview?excluded_ids={fid}'):
            assert client.get(root + suffix).status_code == 403
            assert client.get(root + '/revisions').json() == []
        client.headers['X-CSRF-Token'] = csrf
        assert client.get(root + '/preview', headers={'Origin': 'https://synthetic-attacker.invalid'}).status_code == 403
        assert client.get(root + '/revisions').json() == []
        assert client.get(root + '/preview').status_code == 200
        first = client.get(root + '/revisions').json()[0]['revision_id']
        client.headers.pop('X-CSRF-Token')
        assert client.get(root + '/preview').status_code == 200
        assert client.get(root + '/preview', params={'revision_id': first}).status_code == 200
        assert client.get(root + f'/preview?excluded_ids={fid}').status_code == 403
        assert len(client.get(root + '/revisions').json()) == 1
        client.headers['X-CSRF-Token'] = csrf
        assert client.get(root + f'/preview?excluded_ids={fid}').status_code == 200
        assert len(client.get(root + '/revisions').json()) == 2
