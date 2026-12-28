#!/usr/bin/env python3
"""Synthetic API/UI smoke check for a running release image (stdlib only)."""
import argparse
import base64
import hashlib
import http.cookiejar
import http.client
import json
import os
from pathlib import Path
import time
import urllib.error
import urllib.request

IMAGE = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAACgAAAAeCAIAAADRv8uKAAAAKklEQVR4nO3NMQEAAAgDILV/51nBzwcK0Enqw7ysYrFYLBaLxWKxWCw+WROiAzmaldhuAAAAAElFTkSuQmCC')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--state', type=Path, help='Retain synthetic IDs and hashes for restart/restore verification')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    if args.verify and not args.state:
        parser.error('--verify requires --state')
    base = os.environ.get('REDLEDGER_TEST_URL', 'http://127.0.0.1:8765').rstrip('/')
    password = os.environ.get('REDLEDGER_TEST_PASSWORD')
    if not password or os.environ.get('REDLEDGER_SYNTHETIC_TESTS') != '1':
        raise SystemExit('Set REDLEDGER_SYNTHETIC_TESTS=1 and REDLEDGER_TEST_PASSWORD for a disposable container')
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    csrf = ''

    def call(path, data=None, method=None, content_type=None):
        headers = {}
        if content_type:
            headers['Content-Type'] = content_type
        elif data is not None:
            headers['Content-Type'] = 'application/json'
            data = json.dumps(data).encode()
        if csrf:
            headers['X-CSRF-Token'] = csrf
        request = urllib.request.Request(base + path, data=data, headers=headers, method=method)
        with opener.open(request, timeout=60) as response:
            return response.read()

    for attempt in range(120):
        try:
            assert json.loads(call('/api/health'))['status'] == 'ok'
            break
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):
            time.sleep(0.25)
    else:
        raise RuntimeError('Container did not become healthy')
    assert b'<html' in call('/').lower(), 'Built frontend is missing'
    try:
        call('/api/engagements')
        raise AssertionError('Unauthenticated access unexpectedly succeeded')
    except urllib.error.HTTPError as error:
        assert error.code == 401
    csrf = json.loads(call('/api/auth/login', {'username': 'admin', 'password': password}))['csrf_token']
    if args.verify:
        state = json.loads(args.state.read_text())
    else:
        engagement = json.loads(call('/api/engagements', {'name': 'Synthetic image smoke'}))
        root = f'/api/engagements/{engagement["id"]}'
        excluded = json.loads(call(root + '/findings', {'title': 'SYNTHETIC_EXCLUDED_IMAGE_FINDING'}))
        included = json.loads(call(root + '/findings', {'title': 'SYNTHETIC_INCLUDED_IMAGE_FINDING', 'status': 'confirmed'}))
        boundary = 'redledger-synthetic-image-smoke'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="synthetic.png"\r\nContent-Type: image/png\r\n\r\n'.encode()
                + IMAGE + f'\r\n--{boundary}--\r\n'.encode())
        original = json.loads(call(f'/api/findings/{included["id"]}/screenshots', body,
                                   content_type=f'multipart/form-data; boundary={boundary}'))
        copy = json.loads(call(f'/api/screenshots/{original["id"]}/redactions', {'rectangles': [[0, 0, 10, 10]], 'note': 'Synthetic redaction'}))
        assert original['sha256'] != copy['sha256']
        revision = json.loads(call(root + '/report', {'excluded_finding_ids': [excluded['id']]}))['revision_id']
        state = {'engagement_id': engagement['id'], 'revision_id': revision,
                 'evidence': {str(original['id']): original['sha256'], str(copy['id']): copy['sha256']}, 'formats': {}}
    scan_root = f'/api/engagements/{state["engagement_id"]}/semgrep'
    assert json.loads(call(scan_root + '/scanner'))['available'], 'Packaged Semgrep runtime missing'
    if not args.verify:
        boundary = 'redledger-synthetic-source-upload'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="files"; filename="sample.py"\r\nContent-Type: text/plain\r\n\r\n'
                'def synthetic_calculate(value):\n    return eval(value)\n'
                f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="paths_json"\r\n\r\n'
                '["synthetic-source/sample.py"]'
                f'\r\n--{boundary}--\r\n').encode()
        uploaded = json.loads(call('/api/code-scanner/upload-directory', body, content_type=f'multipart/form-data; boundary={boundary}'))
        assert uploaded['uploaded'] == 1
        scan = json.loads(call(scan_root + '/scans', {'repository': 'synthetic-source', 'profile': 'bundled'}))
        for attempt in range(120):
            history = json.loads(call(scan_root + '/scans'))
            scan = next(row for row in history if row['id'] == scan['id'])
            if scan['status'] not in {'queued', 'running'}:
                break
            time.sleep(0.25)
        assert scan['status'] == 'completed', scan
        assert scan['findings_count'] == 1 and scan['scanned_files'] == 1, scan
        state['semgrep_scan'] = scan
        state['semgrep_results'] = json.loads(call(scan_root))
        assert len(state['semgrep_results']) == 1
    else:
        history = json.loads(call(scan_root + '/scans'))
        assert next(row for row in history if row['id'] == state['semgrep_scan']['id']) == state['semgrep_scan']
        assert json.loads(call(scan_root)) == state['semgrep_results'], 'Semgrep results changed after restart/restore'
    report = f'/api/engagements/{state["engagement_id"]}/report'
    for format in ('md', 'html', 'pdf'):
        content = call(report + f'/download?format={format}&revision_id={state["revision_id"]}')
        assert content, format
        if format == 'pdf':
            assert content.startswith(b'%PDF'), 'PDF renderer unavailable'
        else:
            assert b'SYNTHETIC_EXCLUDED_IMAGE_FINDING' not in content
            assert b'SYNTHETIC_INCLUDED_IMAGE_FINDING' in content
        digest = hashlib.sha256(content).hexdigest()
        if args.verify:
            assert digest == state['formats'][format], f'{format} changed after restart/restore'
        else:
            state['formats'][format] = digest
    preview = call(report + f'/preview?revision_id={state["revision_id"]}')
    assert hashlib.sha256(preview).hexdigest() == state['formats']['html']
    for evidence_id, digest in state['evidence'].items():
        content = call(f'/api/screenshots/{evidence_id}/file')
        assert hashlib.sha256(content).hexdigest() == digest, 'Original/derivative changed after restart/restore'
        assert json.loads(call(f'/api/screenshots/{evidence_id}'))['integrity'] == 'verified'
    if args.state and not args.verify:
        args.state.write_text(json.dumps(state)); args.state.chmod(0o600)
    elif not args.state:
        call(f'/api/engagements/{state["engagement_id"]}', method='DELETE')
    print('Image smoke passed: health, built UI, authentication, local Semgrep scans, originals/derivatives and immutable report formats' + (' after restart/restore' if args.verify else ''))


if __name__ == '__main__':
    main()
