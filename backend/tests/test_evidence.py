import hashlib
import io
import os
import uuid
from pathlib import Path

from PIL import Image
from fastapi.testclient import TestClient as AnonymousClient
from backend.tests.client import TestClient
from backend.main import app
from backend.database import SessionLocal
from backend.models import Screenshot


def image_bytes():
    out = io.BytesIO()
    Image.new('RGB', (40, 30), color='white').save(out, format='PNG')
    return out.getvalue()


def test_evidence_redaction_integrity_links_retention_and_permissions():
    with TestClient(app) as client, AnonymousClient(app) as member:
        eid = client.post('/api/engagements', json={'name': 'Synthetic evidence library'}).json()['id']
        other = client.post('/api/engagements', json={'name': 'Synthetic other library'}).json()['id']
        fid = client.post(f'/api/engagements/{eid}/findings', json={'title': 'Synthetic evidence finding'}).json()['id']
        foreign = client.post(f'/api/engagements/{other}/findings', json={'title': 'Synthetic foreign finding'}).json()['id']
        data = image_bytes()
        response = client.post(f'/api/engagements/{eid}/evidence', files={'file': ('synthetic.png', data, 'image/png')}, data={'caption': 'Synthetic original', 'captured_at': '2026-01-01T10:00:00Z'})
        assert response.status_code == 201, response.text
        original = response.json()
        sid = original['id']
        assert original['sha256'] == hashlib.sha256(data).hexdigest()
        assert original['integrity'] == 'verified'
        assert client.patch(f'/api/screenshots/{sid}', json={'finding_ids': [foreign]}).status_code == 422
        linked = client.patch(f'/api/screenshots/{sid}', json={'finding_ids': [fid]}).json()
        assert linked['finding_ids'] == [fid]
        assert client.get(f'/api/findings/{fid}/screenshots').json()[0]['id'] == sid
        assert client.post(f'/api/screenshots/{sid}/redactions', json={'rectangles': [[39, 0, 2, 3]]}).status_code == 422
        response = client.post(f'/api/screenshots/{sid}/redactions', json={'rectangles': [[0, 0, 10, 10]], 'note': 'Synthetic private region'})
        assert response.status_code == 201, response.text
        copy = response.json()
        assert copy['original_id'] == sid and copy['finding_ids'] == [fid]
        assert client.get(f'/api/screenshots/{sid}/file').content == data
        redacted = client.get(f'/api/screenshots/{copy["id"]}/file').content
        with Image.open(io.BytesIO(redacted)) as image:
            assert image.getpixel((5, 5)) == (0, 0, 0)
            assert image.getpixel((20, 20)) == (255, 255, 255)
        user = client.post('/api/auth/users', json={'username': 'evidence_' + uuid.uuid4().hex[:8], 'password': 'Synthetic-evidence-password-2026'}).json()
        client.put(f'/api/auth/engagements/{other}/members', json={'user_id': user['id'], 'role': 'editor'})
        login = member.post('/api/auth/login', json={'username': user['username'], 'password': 'Synthetic-evidence-password-2026'})
        member.headers['X-CSRF-Token'] = login.json()['csrf_token']
        assert member.get(f'/api/screenshots/{sid}/file').status_code == 404
        assert member.get(f'/api/engagements/{eid}/evidence').status_code == 404
        client.put(f'/api/auth/engagements/{eid}/members', json={'user_id': user['id'], 'role': 'viewer'})
        assert member.get(f'/api/screenshots/{sid}/file').status_code == 200
        assert member.patch(f'/api/screenshots/{sid}', json={'caption': 'Denied'}).status_code == 403
        assert client.delete(f'/api/findings/{fid}').status_code == 204
        assert client.get(f'/api/screenshots/{sid}/file').content == data
        assert client.get(f'/api/screenshots/{sid}').json()['finding_ids'] == []
        assert client.delete(f'/api/screenshots/{sid}').status_code == 204
        assert sid not in [s['id'] for s in client.get(f'/api/engagements/{eid}/evidence').json()]
        assert client.get(f'/api/screenshots/{sid}/file').content == data
        assert client.get(f'/api/engagements/{eid}/evidence?include_archived=true').json()
        assert client.patch(f'/api/screenshots/{sid}', json={'archived': False}).status_code == 200
        with SessionLocal() as db:
            path = Path(db.get(Screenshot, sid).file_path)
            path.write_bytes(b'Synthetic tampered file')
        assert client.get(f'/api/screenshots/{sid}/file').status_code == 409
        assert client.get(f'/api/screenshots/{sid}').json()['integrity'] == 'Evidence integrity check failed'
        path.write_bytes(data)
        assert client.delete(f'/api/engagements/{eid}').status_code == 204
        assert not path.exists()
        with SessionLocal() as db:
            assert db.get(Screenshot, sid) is None
            assert db.get(Screenshot, copy['id']) is None


def test_legacy_attachment_original_survives_asset_and_finding_deletion():
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic attachment retention'}).json()['id']
        fid = client.post(f'/api/engagements/{eid}/findings', json={'title': 'Synthetic attachment finding'}).json()['id']
        aid = client.post(f'/api/engagements/{eid}/assets', json={'name': 'Synthetic asset', 'asset_type': 'host'}).json()['id']
        for kind, record_id in [('findings', fid), ('assets', aid)]:
            upload = client.post(f'/api/{kind}/{record_id}/screenshots', files={'file': ('synthetic.png', image_bytes(), 'image/png')})
            assert upload.status_code == 201, upload.text
            sid = upload.json()['id']
            assert client.delete(f'/api/{kind}/{record_id}').status_code == 204
            assert client.get(f'/api/screenshots/{sid}/file').content == image_bytes()
            assert client.get(f'/api/screenshots/{sid}').json()['engagement_id'] == eid
        bad = client.post(f'/api/engagements/{eid}/evidence', files={'file': ('synthetic.png', b'not an image', 'image/png')})
        assert bad.status_code == 415
        date = client.post(f'/api/engagements/{eid}/evidence', files={'file': ('synthetic.png', image_bytes(), 'image/png')}, data={'captured_at': 'invalid'})
        assert date.status_code == 422


def test_visual_redaction_uses_display_orientation_and_preserves_original():
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic oriented evidence'}).json()['id']
        source = Image.new('RGB', (40, 30), color='white')
        exif = Image.Exif()
        exif[274] = 6  # Browser displays this as 30 x 40 (90 degrees clockwise).
        output = io.BytesIO()
        source.save(output, format='JPEG', exif=exif)
        data = output.getvalue()
        original = client.post(f'/api/engagements/{eid}/evidence', files={'file': ('oriented.jpg', data, 'image/jpeg')}).json()['id']
        response = client.post(f'/api/screenshots/{original}/redactions', json={'rectangles': [[0, 30, 10, 10]]})
        assert response.status_code == 201, response.text
        derived = client.get(f'/api/screenshots/{response.json()["id"]}/file').content
        with Image.open(io.BytesIO(derived)) as image:
            assert image.size == (30, 40)
            assert image.getpixel((5, 35)) == (0, 0, 0)
            assert image.getpixel((20, 20)) == (255, 255, 255)
            assert not image.getexif()
        assert client.get(f'/api/screenshots/{original}/file').content == data
