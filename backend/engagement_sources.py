"""Read-only, lazy source lookups restricted to engagement-associated repositories."""
import os
from pathlib import Path
from fastapi import HTTPException
from backend.models import ScanJob, ScanJobFile, SemgrepScan
from backend.repository_context import MAX_BYTES, lookup as repository_lookup, snapshot


def _valid_repository(name):
    return (isinstance(name, str) and 0 < len(name) <= 255 and name not in {'.', '..'}
            and '/' not in name and '\\' not in name and not name.startswith('.')
            and not any(ord(char) < 32 for char in name))


def _associated_repositories(db, engagement_id, base):
    associated = {}
    for (name,) in db.query(SemgrepScan.repository).filter(SemgrepScan.engagement_id == engagement_id).distinct():
        if _valid_repository(name):
            associated.setdefault(name, set()).add('Semgrep scan')
    paths = db.query(ScanJobFile.file_path).join(ScanJob, ScanJobFile.job_id == ScanJob.id).filter(
        ScanJob.engagement_id == engagement_id, ScanJobFile.file_path.isnot(None)).distinct()
    for (value,) in paths:
        try:
            path = Path(value)
            if '..' in path.parts:
                continue
            relative = Path(os.path.abspath(path)).relative_to(base)
            if len(relative.parts) < 2:
                continue
            name = relative.parts[0]
            if _valid_repository(name):
                associated.setdefault(name, set()).add('AI code review')
        except (TypeError, ValueError, OSError):
            continue
    return [{'repository': name, 'associated_by': sorted(reasons)} for name, reasons in sorted(associated.items())]


class SourceLookup:
    def __init__(self, db, engagement_id, is_admin):
        from backend.routers.code_scanner import _scan_dir
        self.engagement_id = engagement_id
        self.is_admin = bool(is_admin)
        self.base = Path(os.path.abspath(_scan_dir()))
        self.repositories = _associated_repositories(db, engagement_id, self.base) if self.is_admin else []
        self.allowed = {row['repository'] for row in self.repositories}
        self._snapshots, self._errors, self._bytes = {}, {}, 0
        self.inventory = {
            'enabled': self.is_admin, 'repositories': self.repositories[:50],
            'repository_count': len(self.repositories),
            'next_offset': 50 if len(self.repositories) > 50 else None,
            'notice': ('Administrator access required for the shared upload library. Persisted records and inline code remain separate.'
                       if not self.is_admin else
                       'Only repositories associated by engagement Semgrep scans or contained AI review paths are available. '
                       'Unscanned uploads are not implicitly associated. Omit repository in list_source_files to paginate names. '
                       'Availability is checked on first lookup; current source may differ from the scan. No source executes. '
                       'Symlinks, binaries, common secret files and dependency/build directories are excluded. '
                       'Limits: 100 MiB eligible text total per question, 1 MiB per file, 20,000 files/exclusions per repository.'),
        }

    def _get_snapshot(self, repository):
        if repository in self._errors:
            return None, self._errors[repository]
        if repository not in self._snapshots:
            try:
                files, excluded, digest = snapshot(str(self.base), repository)
            except HTTPException as exc:
                failure = {'error': str(exc.detail), 'repository': repository, 'available': False}
                self._errors[repository] = failure
                return None, failure
            size = sum(len(content.encode('utf-8')) for content in files.values())
            if self._bytes + size > MAX_BYTES:
                failure = {'error': 'Source snapshot budget exhausted (100 MiB). Ask about this repository in a new question.',
                           'repository': repository, 'available': False}
                self._errors[repository] = failure
                return None, failure
            self._bytes += size
            self._snapshots[repository] = (files, excluded, digest)
        return self._snapshots[repository], None

    def lookup(self, name, args):
        if not self.is_admin:
            return {'error': 'Administrator access required for uploaded repository source.'}
        if name not in {'list_source_files', 'search_source', 'read_source_file'} or not isinstance(args, dict):
            return {'error': 'Unknown source lookup or invalid arguments.'}
        repository = args.get('repository')
        if name == 'list_source_files' and not repository:
            offset, query = args.get('offset', 0), args.get('query', '')
            if type(offset) is not int or offset < 0 or not isinstance(query, str) or len(query) > 300:
                return {'error': 'Invalid repository query or offset.'}
            matches = [row for row in self.repositories if query.lower() in row['repository'].lower()]
            return {'repositories': matches[offset:offset + 50], 'total': len(matches),
                    'next_offset': offset + 50 if offset + 50 < len(matches) else None}
        if not isinstance(repository, str) or repository not in self.allowed:
            return {'error': 'Repository is not associated with this engagement. List associated repositories first.'}
        result, failure = self._get_snapshot(repository)
        if failure:
            return failure
        files, excluded, digest = result
        action = {'list_source_files': 'list_files', 'search_source': 'search_repo', 'read_source_file': 'read_file'}[name]
        answer = repository_lookup(files, action, {key: value for key, value in args.items() if key != 'repository'})
        answer.update(repository=repository, source_sha256=digest, eligible_files=len(files),
                      excluded_count=len(excluded), source_revision='Current uploaded source; may differ from the scan.',
                      citation={'label': f"{repository}/{answer.get('path', '')}".rstrip('/'),
                                'url': f'/e/{self.engagement_id}/code-review'})
        if name == 'list_source_files':
            answer['excluded_sample'] = excluded[:20]
            answer['excluded_sample_truncated'] = len(excluded) > 20
        return answer


def build_source_inventory(db, engagement_id, is_admin):
    return SourceLookup(db, engagement_id, is_admin).inventory


SOURCE_TOOLS = [{'type': 'function', 'function': {
    'name': name, 'description': description,
    'parameters': {'type': 'object', 'properties': props, 'required': required, 'additionalProperties': False},
}} for name, description, props, required in [
    ('list_source_files', 'Omit repository to list associated repositories; otherwise list eligible paths. Paginate with offset.',
     {'repository': {'type': 'string'}, 'query': {'type': 'string'}, 'offset': {'type': 'integer', 'minimum': 0}}, []),
    ('search_source', 'Search literal text across eligible files in an associated repository. Trace routes, imports, callers and registrations. Paginate with offset.',
     {'repository': {'type': 'string'}, 'query': {'type': 'string'}, 'offset': {'type': 'integer', 'minimum': 0}}, ['repository', 'query']),
    ('read_source_file', 'Read a relative file in an associated repository with line numbers. Paginate long files. Never executes source.',
     {'repository': {'type': 'string'}, 'path': {'type': 'string'}, 'start': {'type': 'integer', 'minimum': 1},
      'count': {'type': 'integer', 'minimum': 1, 'maximum': 400}}, ['repository', 'path']),
]]
