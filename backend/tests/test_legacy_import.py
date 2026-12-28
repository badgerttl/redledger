import io
import json
import zipfile
from backend.tests.client import TestClient
from backend.main import app


def archive(manifest, members=None):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest))
        for name, content in (members or {}).items():
            zf.writestr(name, content)
    return output.getvalue()


def test_legacy_import_rejects_missing_evidence_and_unsafe_paths():
    with TestClient(app) as client:
        manifest = {"version": "1", "engagement": {"name": "Synthetic legacy"},
                    "findings": [{"id": 1, "screenshots": [{"zip_path": "files/missing.png"}]}]}
        for payload in (
            archive(manifest),
            archive({**manifest, "findings": []}, {"../outside.txt": "synthetic"}),
            archive({**manifest, "findings": [{"id": 1, "screenshots": [{"zip_path": "/etc/passwd"}]}]}),
        ):
            result = client.post("/api/engagements/import", files={"file": ("synthetic.zip", payload)})
            assert result.status_code == 400


def test_valid_legacy_import_still_works():
    with TestClient(app) as client:
        payload = archive({"version": "1", "engagement": {"name": "Synthetic legacy compatibility"}})
        result = client.post("/api/engagements/import", files={"file": ("synthetic.zip", payload)})
        assert result.status_code == 201
        assert result.json()["name"] == "Synthetic legacy compatibility"


def test_import_file_failure_rolls_back_database_and_files(monkeypatch):
    from backend.routers import engagement_io
    from backend.data_paths import UPLOAD_DIR, REPORT_DIR
    original_copy = engagement_io.shutil.copy2
    def fail_report_copy(source, destination):
        if destination.parent == REPORT_DIR:
            raise OSError("Synthetic storage failure")
        return original_copy(source, destination)
    monkeypatch.setattr(engagement_io.shutil, "copy2", fail_report_copy)
    with TestClient(app) as client:
        before = client.get("/api/engagements").json()
        files_before = set(UPLOAD_DIR.iterdir())
        manifest = {"version": "1", "engagement": {"name": "Synthetic rollback"},
                    "assets": [{"id": 1, "name": "Synthetic host", "screenshots": [
                        {"zip_path": "files/evidence.png", "filename": "synthetic.png"}]}],
                    "reports": [{"zip_path": "files/report.md", "filename": "engagement_1_report.md"}]}
        payload = archive(manifest, {"files/evidence.png": "synthetic", "files/report.md": "synthetic"})
        response = client.post("/api/engagements/import", files={"file": ("synthetic.zip", payload)})
        assert response.status_code == 400
        assert client.get("/api/engagements").json() == before
        assert set(UPLOAD_DIR.iterdir()) == files_before


def test_legacy_import_rejects_missing_relationships():
    with TestClient(app) as client:
        manifest = {'version': '1', 'engagement': {'name': 'Synthetic bad graph'},
                    'findings': [{'id': 1, 'affected_asset_old_ids': [999]}]}
        response = client.post('/api/engagements/import', files={'file': ('synthetic.zip', archive(manifest))})
        assert response.status_code == 400
