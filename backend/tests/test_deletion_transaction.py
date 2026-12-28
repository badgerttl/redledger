import io
from PIL import Image
import pytest
from sqlalchemy.orm import Session
from backend.main import app
from backend.models import Engagement
from backend.tests.client import TestClient


def test_failed_engagement_delete_preserves_evidence_and_report(monkeypatch):
    with TestClient(app) as client:
        eid = client.post('/api/engagements', json={'name': 'Synthetic atomic deletion'}).json()['id']
        fid = client.post(f'/api/engagements/{eid}/findings', json={'title': 'Synthetic retained finding'}).json()['id']
        image = io.BytesIO()
        Image.new('RGB', (8, 8), 'white').save(image, format='PNG')
        original = image.getvalue()
        evidence = client.post(f'/api/findings/{fid}/screenshots', files={'file': ('synthetic.png', original, 'image/png')}).json()['id']
        revision = client.post(f'/api/engagements/{eid}/report', json={}).json()['revision_id']
        real_commit = Session.commit
        def fail_delete(session):
            if any(isinstance(row, Engagement) for row in session.deleted):
                raise RuntimeError('Synthetic failed transaction')
            return real_commit(session)
        with monkeypatch.context() as patch:
            patch.setattr(Session, 'commit', fail_delete)
            with pytest.raises(RuntimeError, match='Synthetic failed transaction'):
                client.delete(f'/api/engagements/{eid}')
        assert client.get(f'/api/engagements/{eid}').status_code == 200
        assert client.get(f'/api/screenshots/{evidence}/file').content == original
        assert client.get(f'/api/engagements/{eid}/report/download', params={'format': 'pdf', 'revision_id': revision}).content.startswith(b'%PDF')
        assert client.delete(f'/api/engagements/{eid}').status_code == 204
        assert client.get(f'/api/screenshots/{evidence}/file').status_code == 404
