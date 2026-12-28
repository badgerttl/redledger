"""Synthetic folder-upload regressions; never submit source to an AI provider."""
import json
from pathlib import Path

from backend.main import app
from backend.database import DATA_DIR
from backend.tests.client import TestClient


def upload(client):
    return client.post('/api/code-scanner/upload-directory',
                       files=[('files', ('hello.txt', b'Synthetic upload fixture', 'text/plain'))],
                       data={'paths_json': json.dumps(['synthetic-folder/nested/hello.txt'])})


def test_upload_defaults_to_application_data_directory(monkeypatch):
    monkeypatch.delenv('SCAN_DIR', raising=False)
    with TestClient(app) as client:
        expected = Path(DATA_DIR) / 'scan'
        assert Path(client.get('/api/code-scanner/config').json()['scan_dir']) == expected
        response = upload(client)
        assert response.status_code == 200, response.text
        assert response.json()['uploaded'] == 1
        assert response.json()['skipped'] == 0
        assert (expected / 'synthetic-folder/nested/hello.txt').read_bytes() == b'Synthetic upload fixture'
        assert client.get('/api/code-scanner/scan-directories').status_code == 200


def test_upload_preserves_explicit_scan_directory(monkeypatch, tmp_path):
    monkeypatch.setenv('SCAN_DIR', str(tmp_path / 'custom'))
    with TestClient(app) as client:
        response = upload(client)
        assert response.status_code == 200, response.text
        assert (tmp_path / 'custom/synthetic-folder/nested/hello.txt').is_file()


def test_unwritable_upload_storage_returns_actionable_error(monkeypatch, tmp_path):
    base = tmp_path / 'blocked'
    monkeypatch.setenv('SCAN_DIR', str(base))
    mkdir = Path.mkdir
    def denied(path, *args, **kwargs):
        if path == base or base in path.parents:
            raise PermissionError('Synthetic denied storage')
        return mkdir(path, *args, **kwargs)
    with TestClient(app, raise_server_exceptions=False) as client:
        monkeypatch.setattr(Path, 'mkdir', denied)
        for response in [upload(client), client.get('/api/code-scanner/scan-directories')]:
            assert response.status_code == 503, response.text
            assert 'SCAN_DIR' in response.json()['detail']
            assert str(base) not in response.text
