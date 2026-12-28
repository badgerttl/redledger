"""Offline reference inputs and writable-cache regression checks."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import httpx
import pytest

from backend.main import app
from backend.routers import wstg
from backend.tests.client import TestClient


def test_guide_refresh_preserves_readonly_bundle_and_cached_content(tmp_path, monkeypatch):
    bundle, cache = tmp_path / 'bundled', tmp_path / 'cache'
    (bundle / 'tests').mkdir(parents=True)
    (bundle / 'categories').mkdir()
    bundled_test = bundle / 'tests' / 'WSTG-INFO-01.md'
    bundled_test.write_text('Synthetic bundled reference')
    bundled_test.chmod(0o444)
    index = {'version': 'synthetic', 'categories': [{
        'id': 'WSTG-INFO', 'key': 'info', 'folder': 'Synthetic',
        'tests': [{'id': 'WSTG-INFO-01', 'name': 'Synthetic reference'}],
    }]}
    monkeypatch.setattr(wstg, 'WSTG_DIR', bundle)
    monkeypatch.setattr(wstg, 'WSTG_CACHE_DIR', cache)
    monkeypatch.setattr(wstg, '_get_index', lambda: index)
    failing = [False]
    def provider(request):
        if failing[0]:
            return httpx.Response(503)
        if request.url.host == 'api.github.com':
            assert request.url.params['ref'] == wstg.BRANCH
            return httpx.Response(200, json=[
                {'type': 'file', 'name': 'README.md', 'download_url': 'https://synthetic.invalid/category'},
                {'type': 'file', 'name': '01-test.md', 'download_url': 'https://synthetic.invalid/test'},
            ])
        return httpx.Response(200, text='Synthetic refreshed reference')
    actual_client = httpx.AsyncClient
    monkeypatch.setattr(wstg.httpx, 'AsyncClient', lambda **kwargs: actual_client(
        **kwargs, transport=httpx.MockTransport(provider),
    ))
    with TestClient(app) as client:
        assert client.get('/api/guides/wstg/tests/WSTG-INFO-01').json()['content'] == 'Synthetic bundled reference'
        result = client.post('/api/guides/wstg/refresh')
        assert result.status_code == 200
        assert result.json() == {'categories': 1, 'tests': 1, 'errors': []}
        assert client.get('/api/guides/wstg/tests/WSTG-INFO-01').json()['content'] == 'Synthetic refreshed reference'
        assert client.get('/api/guides/wstg/tests/unknown').status_code == 404
        failing[0] = True
        assert client.post('/api/guides/wstg/refresh').json()['errors']
        assert client.get('/api/guides/wstg/tests/WSTG-INFO-01').json()['content'] == 'Synthetic refreshed reference'
    assert bundled_test.read_text() == 'Synthetic bundled reference'
    assert (cache / 'tests' / 'WSTG-INFO-01.md').stat().st_mode & 0o777 == 0o600


def test_guide_manifest_rejects_changed_or_missing_inputs(tmp_path):
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is required for the production documentation verifier')
    files = {
        'guides/wstg/index.json': json.dumps({'categories': [{'key': 'info', 'tests': [{'id': 'WSTG-INFO-01'}]}]}),
        'wstg_checklist.json': json.dumps({'WSTG - Information Gathering': [{'id': 'WSTG-INFO-01'}]}),
        'guides/wstg/categories/info.md': 'Synthetic category',
        'guides/wstg/tests/WSTG-INFO-01.md': 'Synthetic reference',
    }
    manifest = {'version': 1, 'source_revision': 'a' * 40, 'files': {}}
    for name, content in files.items():
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        raw = target.read_bytes()
        manifest['files'][name] = {'sha256': hashlib.sha256(raw).hexdigest(), 'size': len(raw)}
    (tmp_path / 'guides/wstg-manifest.json').write_text(json.dumps(manifest, sort_keys=True))
    script = Path(__file__).resolve().parents[1] / 'scripts/verify_wstg.mjs'
    def verify():
        return subprocess.run([node, str(script), str(tmp_path)], capture_output=True, text=True)
    assert verify().returncode == 0
    reference = tmp_path / 'guides/wstg/tests/WSTG-INFO-01.md'
    reference.write_text('Synthetic modified reference')
    assert verify().returncode != 0
    reference.unlink()
    assert verify().returncode != 0
