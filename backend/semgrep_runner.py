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
from functools import lru_cache
import yaml
from backend.database import SessionLocal
from backend.models import SemgrepScan, SemgrepResult
from backend.semgrep_settings import ScanSettings
from backend.scan_diagnostics import summarize_errors
from backend import semgrep_profiles

RULES = Path(__file__).parent / 'semgrep_rules' / 'baseline.yml'
COMMUNITY = RULES.parent / 'community' / 'njsscan'
MAX_FILES = 100000
MAX_BYTES = 500 * 1024 * 1024
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_SECONDS = 1800
MAX_OUTPUT_BYTES = 20 * 1024 * 1024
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


@lru_cache(maxsize=1)
def community_classifications():
    result = {}
    for path in sorted((COMMUNITY / 'rules').rglob('*.yaml')):
        for rule in yaml.safe_load(path.read_bytes()).get('rules', []):
            result[rule['id']] = {'technology': 'JavaScript, TypeScript',
                                  'vulnerability_class': path.parent.name.replace('_', ' ').title()}
    return result


def record_skip(diagnostics, path, reason, kind='file'):
    diagnostics['reasons'][reason] = diagnostics['reasons'].get(reason, 0) + 1
    if len(diagnostics['details']) < 200:
        diagnostics['details'].append({'path': path, 'reason': reason, 'kind': kind})
    else:
        diagnostics['truncated'] = True


async def snapshot(source, destination, settings=None):
    """Read regular files using directory FDs; never follow uploaded symlinks."""
    settings = settings or ScanSettings()
    file_limit = min(settings.max_file_bytes, MAX_FILE_BYTES)
    source_limit = min(settings.max_source_bytes, MAX_BYTES)
    entry_limit = min(settings.max_entries, MAX_FILES)
    excluded = set(settings.excluded_directories) | {'.git', '.svn'}
    digest = hashlib.sha256()
    count = total = skipped = seen = omitted = 0
    diagnostics = {'copied': [], 'reasons': {}, 'details': [], 'truncated': False}
    root_fd = os.open(source, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for current, dirs, files, directory_fd in os.fwalk('.', dir_fd=root_fd, follow_symlinks=False):
            await asyncio.sleep(0)
            seen += len(dirs) + len(files)
            if seen > entry_limit:
                raise ScanError(f'Repository exceeds the configured {entry_limit:,}-entry scan limit.')
            if len(Path(current).parts) > 40:
                raise ScanError('Repository nesting exceeds the scan limit.')
            for name in sorted(dirs):
                if name in excluded or (not settings.include_hidden_directories and name.startswith('.')):
                    record_skip(diagnostics, str(Path(current) / name), 'excluded_directory', 'directory')
            dirs[:] = sorted(name for name in dirs if name not in excluded and (settings.include_hidden_directories or not name.startswith('.')))
            for name in sorted(files):
                await asyncio.sleep(0)
                rel = Path(current) / name
                fd = None
                try:
                    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
                    info = os.fstat(fd)
                    if not stat.S_ISREG(info.st_mode):
                        record_skip(diagnostics, str(rel), 'file_size_or_type_limit')
                        omitted += 1
                        skipped += 1
                        continue
                    with os.fdopen(fd, 'rb') as stream:
                        fd = None
                        data = stream.read(file_limit + 1)
                    if b'\0' in data[:8192]:
                        record_skip(diagnostics, str(rel), 'binary_file')
                        skipped += 1
                        continue
                    if len(data) > file_limit:
                        record_skip(diagnostics, str(rel), 'file_size_or_type_limit')
                        omitted += 1
                        skipped += 1
                        continue
                    total += len(data)
                    if total > source_limit:
                        raise ScanError('Repository exceeds the configured source scan limit.')
                    target = destination / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
                    digest.update(str(rel).encode() + b'\0' + hashlib.sha256(data).digest())
                    diagnostics['copied'].append(str(rel))
                    count += 1
                except OSError as exc:
                    raise ScanError('A source file could not be read safely. Remove symlinks and check upload permissions.') from exc
                finally:
                    if fd is not None:
                        os.close(fd)
    finally:
        os.close(root_fd)
    if not count:
        raise ScanError('No readable text source files found within the selected scope.')
    return digest.hexdigest(), skipped, omitted, diagnostics


def store_results(scan_id, payload, source_hash, skipped, omitted=0, diagnostics=None, profile_info=None):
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
            classification = community_classifications().get(values['check_id'], {})
            for field in ('technology', 'vulnerability_class'):
                values[field] = values[field] or classification.get(field, '')
            values['owasp'] = values['owasp'] or _text(meta.get('owasp-web'))
            db.add(SemgrepResult(engagement_id=job.engagement_id, **values))
        engine_skips = payload.get('paths', {}).get('skipped', [])
        if diagnostics is not None:
            scanned = {str(Path(path)) for path in payload.get('paths', {}).get('scanned', [])}
            engine_reasons = {str(Path(item.get('path', ''))): item.get('reason', 'not_selected_by_engine') for item in engine_skips if isinstance(item, dict)}
            for path in diagnostics['copied']:
                if path not in scanned:
                    reason = engine_reasons.get(path, 'not_selected_by_engine')
                    if not isinstance(reason, str) or not reason.replace('_', '').isalnum():
                        reason = 'not_selected_by_engine'
                    record_skip(diagnostics, path, reason)
                    skipped += 1
            metadata = profile_info or next(item for item in semgrep_profiles.profiles_info() if item['id'] == 'bundled')
            job.rule_count = metadata['rule_count']
            executed = payload.get('time', {}).get('rules')
            job.rules_run = len(set(executed)) if isinstance(executed, list) else None
            job.coverage_json = json.dumps({'skipped_reasons': diagnostics['reasons'], 'skipped_details': diagnostics['details'],
                'skipped_details_truncated': diagnostics['truncated'], 'rules_sha256': metadata['rules_sha256'], 'source': metadata.get('source', '')})
        errors = payload.get('errors', [])
        job.source_sha256 = source_hash
        job.findings_count = len(payload['results'])
        job.scanned_files = len(payload.get('paths', {}).get('scanned', []))
        job.skipped_files = skipped if diagnostics is not None else skipped + len(engine_skips)
        job.error_count = len(errors)
        if errors:
            coverage = json.loads(job.coverage_json or '{}')
            coverage['diagnostics'] = summarize_errors(errors, diagnostics['copied'] if diagnostics else [])
            job.coverage_json = json.dumps(coverage)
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
        with SessionLocal() as db:
            job = db.get(SemgrepScan, scan_id)
            if not job:
                return
            settings = ScanSettings.model_validate_json(job.settings_json or '{}')
            profile = job.profile
        async with asyncio.timeout(min(settings.timeout_seconds, MAX_SECONDS)):
            with SessionLocal() as db:
                job = db.get(SemgrepScan, scan_id)
                if not job or job.status != 'queued':
                    return
                job.status = 'running'
                db.commit()
            profile_info = await semgrep_profiles.resolve_profile(profile)
            with SessionLocal() as db:
                job = db.get(SemgrepScan, scan_id)
                if not job or job.status != 'running':
                    return
                job.rule_pack = profile_info['rule_pack']
                job.rule_count = profile_info['rule_count']
                db.commit()
            with tempfile.TemporaryDirectory(prefix='redledger-semgrep-') as temp:
                root = Path(temp)
                source_dir = root / 'source'
                source_dir.mkdir()
                source_hash, skipped, omitted, diagnostics = await snapshot(source, source_dir, settings)
                (source_dir / '.semgrepignore').write_text('')
                environment = {
                    'PATH': os.defpath, 'LANG': 'C.UTF-8', 'HOME': str(root),
                    'XDG_CACHE_HOME': str(root / 'cache'), 'TMPDIR': str(root),
                    'SEMGREP_SETTINGS_FILE': str(root / 'settings.yml'), 'SEMGREP_LOG_FILE': str(root / 'semgrep.log'),
                    'SEMGREP_SEND_METRICS': 'off', 'SEMGREP_ENABLE_VERSION_CHECK': '0', 'SEMGREP_ENABLE_TELEMETRY': '0',
                }
                with (root / 'output.json').open('wb') as output:
                    process = await asyncio.create_subprocess_exec(
                        binary, 'scan', *[argument for config in profile_info['configs'] for argument in ('--config', str(config.resolve()))], '--json', '--verbose', '--time', '--no-rewrite-rule-ids',
                        '--metrics=off', '--disable-version-check', '--no-git-ignore',
                        '--jobs', str(settings.workers), '--timeout', '5', '--max-memory', str(settings.max_memory_mb),
                        '--max-target-bytes', str(settings.max_file_bytes), '.', cwd=source_dir, env=environment,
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
                store_results(scan_id, payload, source_hash, skipped, omitted, diagnostics, profile_info)
    except asyncio.CancelledError:
        await _stop(process)
        _finish(scan_id, 'cancelled', 'Scan cancelled; existing results were retained.')
    except asyncio.TimeoutError:
        await _stop(process)
        _finish(scan_id, 'failed', 'Scan exceeded the configured time limit. Increase the timeout or scan a smaller source folder.')
    except (ScanError, semgrep_profiles.ProfileError) as exc:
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
