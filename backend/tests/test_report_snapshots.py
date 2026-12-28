"""API regressions. DATA_DIR is isolated before importing the application."""
import io
import os
import tempfile


from backend.tests.client import TestClient
from pypdf import PdfReader
from backend.main import app
from backend.database import Base, engine, SessionLocal
from backend.models import Engagement, Finding


def test_exclusions_across_all_formats():
    with TestClient(app) as client:
        with SessionLocal() as db:
            engagement = Engagement(name="Synthetic report regression")
            db.add(engagement)
            db.flush()
            included = Finding(engagement_id=engagement.id, title="SYNTHETIC_INCLUDED")
            excluded = Finding(engagement_id=engagement.id, title="SYNTHETIC_EXCLUDED")
            db.add_all([included, excluded])
            db.commit()
            eid, excluded_id = engagement.id, excluded.id
        root = f"/api/engagements/{eid}/report"
        response = client.post(root, json={"excluded_finding_ids": [excluded_id]})
        assert response.status_code == 200
        revision = response.json().get("revision_id")
        params = {"revision_id": revision} if revision else {}
        preview = client.get(root + "/preview", params={**params, "excluded_ids": str(excluded_id)})
        outputs = {"preview": preview.text}
        for format in ("md", "html", "pdf"):
            response = client.get(root + "/download", params={**params, "format": format})
            assert response.status_code == 200
            outputs[format] = ("\n".join(page.extract_text() for page in PdfReader(io.BytesIO(response.content)).pages)
                               if format == "pdf" else response.text)
        for format, content in outputs.items():
            assert "SYNTHETIC_INCLUDED" in content, format
            assert "SYNTHETIC_EXCLUDED" not in content, format


def test_revision_retains_content_and_zero_finding_reports():
    with TestClient(app) as client:
        with SessionLocal() as db:
            engagement = Engagement(name="Synthetic immutable report")
            other = Engagement(name="Synthetic other engagement")
            db.add_all([engagement, other])
            db.flush()
            finding = Finding(engagement_id=engagement.id, title="Original synthetic title")
            db.add(finding)
            db.commit()
            eid, oid, fid = engagement.id, other.id, finding.id
        root = f"/api/engagements/{eid}/report"
        revision = client.post(root, json={}).json()["revision_id"]
        original = {fmt: client.get(root + "/download", params={"format": fmt, "revision_id": revision}).content
                    for fmt in ("md", "html", "pdf")}
        with SessionLocal() as db:
            db.get(Finding, fid).title = "Changed synthetic title"
            db.commit()
        empty = client.post(root, json={"excluded_finding_ids": [fid]})
        assert empty.status_code == 200
        assert empty.json()["revision_id"] != revision
        for fmt, content in original.items():
            assert client.get(root + "/download", params={"format": fmt, "revision_id": revision}).content == content
            response = client.get(root + "/download", params={"format": fmt})
            assert response.status_code == 200
            text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(response.content)).pages) if fmt == "pdf" else response.text
            assert "Changed synthetic title" not in text
        assert client.get(root + "/preview", params={"revision_id": revision}).content == original["html"]
        assert client.get(f"/api/engagements/{oid}/report/download", params={"revision_id": revision}).status_code == 404
        assert client.post(root, json={"excluded_finding_ids": [999999]}).status_code == 422
        assert client.get(root + "/preview?excluded_ids=bad").status_code == 422
        assert client.post(f"/api/engagements/{oid}/report", json={}).status_code == 200


def test_document_rendering_escapes_active_content():
    with TestClient(app) as client:
        with SessionLocal() as db:
            engagement = Engagement(name="<script>alert('synthetic')</script>")
            db.add(engagement)
            db.flush()
            db.add(Finding(engagement_id=engagement.id, title="Synthetic rendering",
                           description='<img src="http://invalid.test/track"><script>alert(1)</script>'))
            db.commit()
            eid = engagement.id
        root = f"/api/engagements/{eid}/report"
        assert client.post(root, json={}).status_code == 200
        response = client.get(root + "/preview")
        assert "<script>" not in response.text
        assert 'src="http://invalid.test/track"' not in response.text
        assert "default-src 'none'" in response.headers["content-security-policy"]



def test_evidence_bytes_and_captions_are_frozen(tmp_path):
    import base64
    import json
    from pathlib import Path
    from PIL import Image
    from backend.data_paths import UPLOAD_DIR
    from backend.models import Screenshot, ReportRevision
    with TestClient(app) as client:
        image_path = UPLOAD_DIR / "synthetic.png"
        Image.new("RGB", (4, 4), color="red").save(image_path)
        original_image = image_path.read_bytes()
        with SessionLocal() as db:
            eng = Engagement(name="Synthetic evidence")
            db.add(eng)
            db.flush()
            finding = Finding(engagement_id=eng.id, title="Synthetic evidence finding")
            db.add(finding)
            db.flush()
            screenshot = Screenshot(finding_id=finding.id, file_path=str(image_path), filename="synthetic.png", caption="Original synthetic caption")
            db.add(screenshot)
            db.commit()
            eid, sid = eng.id, screenshot.id
        root = f"/api/engagements/{eid}/report"
        response = client.post(root, json={})
        assert response.status_code == 200
        revision = response.json()["revision_id"]
        before = {fmt: client.get(root + "/download", params={"format": fmt, "revision_id": revision}).content
                  for fmt in ("md", "html", "pdf")}
        image_path.unlink()
        with SessionLocal() as db:
            db.get(Screenshot, sid).caption = "Changed synthetic caption"
            db.commit()
            snapshot = json.loads(db.get(ReportRevision, revision).snapshot_json)
            assert base64.b64decode(snapshot["findings"][0]["screenshots"][0]["original_base64"]) == original_image
        for fmt, content in before.items():
            response = client.get(root + "/download", params={"format": fmt, "revision_id": revision})
            assert response.content == content
            text = "\n".join(p.extract_text() for p in PdfReader(io.BytesIO(content)).pages) if fmt == "pdf" else response.text
            assert "Original synthetic caption" in text
            assert "Changed synthetic caption" not in text
        assert client.post(root, json={}).status_code == 409
        # Restore fixture so unrelated private recovery checks have complete evidence.
        image_path.write_bytes(original_image)
