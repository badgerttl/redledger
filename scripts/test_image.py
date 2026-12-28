#!/usr/bin/env python3
"""Run/restart/recover a disposable Docker image with synthetic data only."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]


def main():
    image = os.environ.get('REDLEDGER_TEST_IMAGE', 'redledger:ci')
    token = 'redledger-synthetic-' + uuid.uuid4().hex[:12]
    original_volume, restored_volume = token + '-data', token + '-restored'
    original_name, restored_name = token + '-app', token + '-recovered'
    env = os.environ.copy()
    env.update(REDLEDGER_ADMIN_PASSWORD=secrets.token_urlsafe(32), REDLEDGER_SYNTHETIC_TESTS='1')
    env['REDLEDGER_TEST_PASSWORD'] = env['REDLEDGER_ADMIN_PASSWORD']

    def docker(*args, capture=False):
        result = subprocess.run(['docker', *args], cwd=ROOT, env=env, check=True,
                                text=True, capture_output=capture, timeout=180)
        return result.stdout.strip() if capture else None

    def service(name, volume, data_dir='/app/data'):
        docker('run', '--detach', '--name', name, '--read-only', '--cap-drop', 'ALL',
               '--security-opt', 'no-new-privileges', '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m',
               '--mount', f'type=volume,source={volume},target=/app/data',
               '--publish', '127.0.0.1::8000', '--env', 'REDLEDGER_ADMIN_PASSWORD',
               '--env', f'DATA_DIR={data_dir}', '--env', f'SCAN_DIR={data_dir}/scan', image)
        assert docker('exec', name, 'id', '-u', capture=True) == '10001'
        port = docker('port', name, '8000/tcp', capture=True).split(':')[-1]
        env['REDLEDGER_TEST_URL'] = 'http://127.0.0.1:' + port

    def smoke(state, verify=False):
        command = [sys.executable, str(ROOT / 'scripts/image-smoke.py'), '--state', str(state)]
        if verify:
            command.append('--verify')
        subprocess.run(command, cwd=ROOT, env=env, check=True, timeout=120)

    with tempfile.TemporaryDirectory(prefix='redledger-image-synthetic-') as tmp:
        temporary = Path(tmp)
        # Only synthetic recovery archives live here; their own mode is owner-only.
        archive_dir = temporary / 'archives'; archive_dir.mkdir(mode=0o777); archive_dir.chmod(0o777)
        state = temporary / 'state.json'
        try:
            docker('volume', 'create', original_volume)
            docker('volume', 'create', restored_volume)
            service(original_name, original_volume)
            smoke(state)
            docker('restart', original_name)
            port = docker('port', original_name, '8000/tcp', capture=True).split(':')[-1]
            env['REDLEDGER_TEST_URL'] = 'http://127.0.0.1:' + port
            smoke(state, verify=True)
            docker('stop', original_name)
            docker('run', '--rm', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                   '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m', '--entrypoint', 'python',
                   '--mount', f'type=volume,source={original_volume},target=/app/data,readonly',
                   '--mount', f'type=bind,source={archive_dir},target=/archive', image,
                   '-m', 'backend.recovery', 'backup', '--data-dir', '/app/data', '--output', '/archive/recovery.zip')
            docker('run', '--rm', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                   '--tmpfs', '/tmp:rw,nosuid,nodev,size=256m', '--entrypoint', 'python',
                   '--mount', f'type=volume,source={restored_volume},target=/app/data',
                   '--mount', f'type=bind,source={archive_dir},target=/archive,readonly', image,
                   '-m', 'backend.recovery', 'restore', '--archive', '/archive/recovery.zip',
                   '--destination', '/app/data/restored', '--runtime-data-dir', '/app/data/restored')
            service(restored_name, restored_volume, '/app/data/restored')
            smoke(state, verify=True)
            print('Native image passed non-root/read-only runtime, restart persistence and complete recovery to a new data path')
        except Exception:
            for name in (original_name, restored_name):
                subprocess.run(['docker', 'logs', '--tail', '80', name], check=False)
            raise
        finally:
            for name in (original_name, restored_name):
                subprocess.run(['docker', 'rm', '--force', name], capture_output=True, check=False)
            for volume in (original_volume, restored_volume):
                subprocess.run(['docker', 'volume', 'rm', volume], capture_output=True, check=False)


if __name__ == '__main__':
    main()
