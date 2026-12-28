"""Bounded local Semgrep execution over a private source snapshot."""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import stat
import tempfile
from backend.database import SessionLocal
from backend.models import SemgrepScan, SemgrepResult

RULE_PACK = 'redledger-baseline-v1'
RULES = Path(__file__).parent / 'semgrep_rules' / 'baseline.yml'
MAX_FILES = 10000
MAX_BYTES = 100 * 1024 * 1024
MAX_FILE_BYTES = 1024 * 1024
MAX_SECONDS = 300
MAX_OUTPUT_BYTES = 20 * 1024 * 1024
SKIP_DIRS = {'.git', '.svn', 'node_modules', 'vendor', '.venv', 'venv', '__pycache__', 'dist', 'build', 'coverage'}
EXTENSIONS = {'.py', '.js', '.jsx', '.ts', '.tsx', '.java', '.php'}
_tasks = {}


class ScanError(ValueError):
    """Safe, fixed user-facing scan failure."""



def executable():
    return shutil.which(os.environ.get('REDLEDGER_SEMGREP_BINARY', '').strip() or 'semgrep')


def _finish(scan_id, status, message=''):
    with SessionLocal() as db:
        job = db.get(SemgrepScan, scan_id)
        if job and job.status in {'queued', 'running'}:
            job.status = status
            job.error_message = message
            job.finished_at = datetime.now(timezone.utc)
            db.commit()


def _text(value):
    return ', '.join(str(item) for item in value) if isinstance(value, list) else str(value or '')


async def snapshot(source, destination):
    """Read regular files using directory FDs; never follow uploaded symlinks."""
    digest = hashlib.sha256()
    count = total = skipped = seen = omitted = 0
    root_fd = os.open(source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for current, dirs, files, directory_fd in os.fwalk('.', dir_fd=root_fd, follow_symlinks=False):
            await asyncio.sleep(0)
            seen += len(dirs) + len(files)
            if seen > MAX_FILES:
                raise ScanError('Repository exceeds the 10,000-entry scan limit. Upload a smaller source folder.')
            if len(Path(current).parts) > 40:
                raise ScanError('Repository nesting exceeds the scan limit.')
            dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS and not name.startswith('.'))
            for name in sorted(files):
                await asyncio.sleep(0)
                rel = Path(current) / name
                if rel.suffix.lower() not in EXTENSIONS:
                    skipped += 1
                    continue
                fd = None
                try:
                    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
                        omitted += 1
                        skipped += 1
                        continue
                    with os.fdopen(fd, 'rb') as stream:
                        fd = None
                        data = stream.read(MAX_FILE_BYTES + 1)
                    if len(data) > MAX_FILE_BYTES:
                        omitted += 1
                        skipped += 1
                        continue
                    total += len(data)
                    if total > MAX_BYTES:
                        raise ScanError('Repository exceeds the 100 MB source scan limit.')
                    target = destination / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                    digest.update(str(rel).encode() + b'\0' + hashlib.sha256(data).digest())
                    count += 1
                except OSError as exc:
                    raise ScanError('A source file could not be read safely. Remove symlinks and check upload permissions.') from exc
                finally:
                    if fd is not None:
                        os.close(fd)
    finally:
        os.close(root_fd)
    if not count:
        raise ScanError('No supported source files found. This rule pack covers Python, JavaScript/TypeScript, Java and PHP.')
    return digest.hexdigest(), skipped, omitted


def store_results(scan_id, payload, source_hash, skipped, omitted=0):
    if not isinstance(payload, dict) or not isinstance(payload.get('results'), list):
        raise ScanError('Semgrep returned an invalid result document.')
    with SessionLocal() as db:
        job = db.get(SemgrepScan, scan_id)
        if not job or job.status != 'running':
            return
        existing = {(row.check_id, row.path, row.line, row.col, row.message) for row in db.query(SemgrepResult).filter_by(engagement_id=job.engagement_id)}
        for result in payload['results']:
            extra = result.get('extra', {})
            meta = extra.get('metadata', {})
            relative = Path(result.get('path', ''))
            if relative.is_absolute() or '..' in relative.parts:
                raise ScanError('Semgrep returned a path outside the source snapshot.')
            values = dict(check_id=_text(result.get('check_id')), path=str(Path(job.repository) / relative),
                          line=int(result.get('start', {}).get('line', 0)), col=int(result.get('start', {}).get('col', 0)),
                          message=_text(extra.get('message')), severity=_text(extra.get('severity')).upper(),
                          lines=_text(extra.get('lines')))
            key = tuple(values[field] for field in ('check_id', 'path', 'line', 'col', 'message'))
            if key in existing:
                continue
            existing.add(key)
            values.update({field: _text(meta.get(field)) for field in ('technology', 'vulnerability_class', 'likelihood', 'impact', 'confidence', 'cwe', 'owasp')})
            db.add(SemgrepResult(engagement_id=job.engagement_id, **values))
        errors = payload.get('errors', [])
        job.source_sha256 = source_hash
        job.findings_count = len(payload['results'])
        job.scanned_files = len(payload.get('paths', {}).get('scanned', []))
        job.skipped_files = skipped + len(payload.get('paths', {}).get('skipped', []))
        job.error_count = len(errors)
        job.status = 'partial' if errors or omitted or not job.scanned_files else 'completed'
        job.error_message = (f'{omitted} supported source files exceeded scan limits; results are partial.' if omitted else f'Semgrep reported {len(errors)} parsing or scan errors; review partial results.' if errors else
                             'No files were analyzed. This is not a clean scan.' if not job.scanned_files else '')
        job.finished_at = datetime.now(timezone.utc)
        db.commit()


async def _stop(process):
    if process and process.returncode is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        try:
            await asyncio.wait_for(process.communicate(), 3)
        except asyncio.TimeoutError:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            await process.communicate()


async def run(scan_id, source, binary):
    process = None
    try:
        async with asyncio.timeout(MAX_SECONDS):
            with SessionLocal() as db:
                job = db.get(SemgrepScan, scan_id)
                if not job or job.status != 'queued':
                    return
                job.status = 'running'
                db.commit()
            with tempfile.TemporaryDirectory(prefix='redledger-semgrep-') as temp:
                root = Path(temp)
                source_dir = root / 'source'
                source_dir.mkdir()
                source_hash, skipped, omitted = await snapshot(source, source_dir)
                (source_dir / '.semgrepignore').write_text('')
                environment = {
                    'PATH': os.defpath, 'LANG': 'C.UTF-8', 'HOME': str(root),
                    'XDG_CACHE_HOME': str(root / 'cache'), 'TMPDIR': str(root),
                    'SEMGREP_SETTINGS_FILE': str(root / 'settings.yml'), 'SEMGREP_LOG_FILE': str(root / 'semgrep.log'),
                    'SEMGREP_SEND_METRICS': 'off', 'SEMGREP_ENABLE_VERSION_CHECK': '0', 'SEMGREP_ENABLE_TELEMETRY': '0',
                }
                with (root / 'output.json').open('wb') as output:
                    process = await asyncio.create_subprocess_exec(
                        binary, 'scan', '--config', str(RULES.resolve()), '--json', '--quiet',
                        '--metrics=off', '--disable-version-check', '--no-git-ignore',
                        '--jobs', '2', '--timeout', '5', '--max-memory', '512',
                        '--max-target-bytes', str(MAX_FILE_BYTES), '.', cwd=source_dir, env=environment,
                        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
                    output_size = 0
                    while chunk := await process.stdout.read(65536):
                        output_size += len(chunk)
                        if output_size > MAX_OUTPUT_BYTES:
                            raise ScanError('Scan output exceeds 20 MB. Scan a smaller source folder.')
                        output.write(chunk)
                    await process.wait()
                if process.returncode != 0:
                    raise ScanError('Semgrep could not complete the scan. Check the installed runtime and bundled rule pack.')
                if (root / 'output.json').stat().st_size > 20 * 1024 * 1024:
                    raise ScanError('Scan output exceeds 20 MB. Scan a smaller source folder.')
                payload = json.loads((root / 'output.json').read_text())
                store_results(scan_id, payload, source_hash, skipped, omitted)
    except asyncio.CancelledError:
        await _stop(process)
        _finish(scan_id, 'cancelled', 'Scan cancelled; existing results were retained.')
    except asyncio.TimeoutError:
        await _stop(process)
        _finish(scan_id, 'failed', 'Scan exceeded the five-minute limit. Scan a smaller source folder.')
    except ScanError as exc:
        await _stop(process)
        _finish(scan_id, 'failed', str(exc))
    except Exception:
        await _stop(process)
        _finish(scan_id, 'failed', 'Local Semgrep scan failed. Check runtime installation and source storage permissions.')
    finally:
        _tasks.pop(scan_id, None)


def launch(scan_id, source, binary):
    task = asyncio.create_task(run(scan_id, source, binary))
    _tasks[scan_id] = task
    task.add_done_callback(lambda _task: _tasks.pop(scan_id, None))


def recover_interrupted():
    with SessionLocal() as db:
        db.query(SemgrepScan).filter(SemgrepScan.status.in_(['queued', 'running'])).update({
            'status': 'interrupted', 'error_message': 'Application restarted before this scan completed. Start a new scan.',
            'finished_at': datetime.now(timezone.utc)})
        db.commit()


async def shutdown():
    tasks = list(_tasks.values())
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    _tasks.clear()
