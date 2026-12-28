#!/usr/bin/env python3
"""Run browser workflows against a new, disposable FastAPI instance only."""
import os
import http.client
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def main():
    if not (ROOT / 'frontend/dist/index.html').is_file():
        raise SystemExit('Build the frontend first: npm --prefix frontend run build')
    if not (ROOT / 'frontend/node_modules/playwright').is_dir():
        raise SystemExit('Install locked frontend dependencies first: npm --prefix frontend ci')
    with tempfile.TemporaryDirectory(prefix='redledger-browser-synthetic-') as temp:
        data = Path(temp)
        started_at = time.time()
        with socket.socket() as listener:
            listener.bind(('127.0.0.1', 0))
            port = listener.getsockname()[1]
        url = f'http://127.0.0.1:{port}'
        env = {key: value for key, value in os.environ.items()
               if not key.startswith('REDLEDGER_') and key not in {'DATA_DIR', 'SCAN_DIR', 'LLM_PROXY_URL', 'LLM_PROXY_API_KEY'}}
        if os.environ.get('REDLEDGER_SEMGREP_BINARY'):
            env['REDLEDGER_SEMGREP_BINARY'] = os.environ['REDLEDGER_SEMGREP_BINARY']
        password = secrets.token_urlsafe(32)
        env.update(DATA_DIR=str(data / 'data'), SCAN_DIR=str(data / 'scan'),
                   REDLEDGER_ADMIN_USERNAME='admin', REDLEDGER_ADMIN_PASSWORD=password,
                   REDLEDGER_PUBLIC_URL=url, REDLEDGER_AI_ENABLED='false',
                   REDLEDGER_SYNTHETIC_TESTS='1', REDLEDGER_TEST_PASSWORD=password,
                   REDLEDGER_TEST_URL=url)
        with (data / 'server.log').open('w+') as log:
            server = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'backend.main:app',
                                       '--host', '127.0.0.1', '--port', str(port), '--no-access-log'],
                                      cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT)
            try:
                for attempt in range(300):
                    if server.poll() is not None:
                        raise RuntimeError('Synthetic application exited during startup')
                    try:
                        with urllib.request.urlopen(url + '/api/health', timeout=1) as response:
                            if response.status == 200:
                                break
                    except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException):
                        time.sleep(0.1)
                else:
                    raise RuntimeError('Synthetic application failed to become healthy')
                scripts = sorted((ROOT / 'frontend/tests').glob('*-browser.cjs'))
                if not scripts:
                    raise RuntimeError('No browser suites found')
                for script in scripts:
                    print(f'Running {script.name}', flush=True)
                    subprocess.run(['node', str(script)], cwd=ROOT, env=env, check=True, timeout=240)
                print(f'Passed {len(scripts)} browser suites against isolated synthetic data', flush=True)
            except Exception:
                log.flush(); log.seek(0)
                print(log.read()[-12000:], file=sys.stderr)
                raise
            finally:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill(); server.wait(timeout=10)
                artifacts = os.environ.get('REDLEDGER_TEST_ARTIFACTS_DIR')
                if artifacts:
                    target = Path(artifacts).resolve(); target.mkdir(parents=True, exist_ok=True)
                    for screenshot in Path(tempfile.gettempdir()).glob('redledger-*.png'):
                        if screenshot.stat().st_mtime >= started_at:
                            shutil.copy2(screenshot, target / screenshot.name)


if __name__ == '__main__':
    main()
