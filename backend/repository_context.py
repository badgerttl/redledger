"""Read-only, no-follow source snapshots and bounded model lookup tools."""
import hashlib
import json
import os
from pathlib import Path
import stat

from fastapi import HTTPException

MAX_BYTES = 100 * 1024 * 1024
MAX_FILE = 1024 * 1024
EXCLUDED = {'.git', 'node_modules', '.venv', 'venv', '__pycache__', 'dist', 'build', '.aws', '.ssh'}


def private(name):
    lower = name.lower()
    return lower.startswith('.env') or lower.endswith(('.pem', '.key', '.p12', '.pfx', '.sqlite', '.db')) or lower in {'credentials', 'id_rsa', 'id_ed25519'}


def snapshot(base, repository):
    if not repository or repository in {'.', '..'} or '/' in repository or '\\' in repository:
        raise HTTPException(422, 'Select an uploaded repository.')
    files, skipped, total = {}, [], 0
    try:
        base_fd = os.open(base, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            root = os.open(repository, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=base_fd)
        finally:
            os.close(base_fd)
        try:
            for current, dirs, names, directory_fd in os.fwalk('.', dir_fd=root, follow_symlinks=False):
                # fwalk never follows directory symlinks. Record exclusions explicitly.
                allowed = []
                for name in dirs:
                    rel = str(Path(current) / name)
                    if name in EXCLUDED or name.startswith('.') or stat.S_ISLNK(os.stat(name, dir_fd=directory_fd, follow_symlinks=False).st_mode):
                        skipped.append({'path': rel, 'reason': 'Excluded directory or symlink'})
                    else:
                        allowed.append(name)
                dirs[:] = sorted(allowed)
                if len(Path(current).parts) > 40:
                    raise HTTPException(413, 'Repository exceeds the supported directory depth (40).')
                for name in sorted(names):
                    rel = str(Path(current) / name)
                    if len(files) + len(skipped) >= 20000:
                        raise HTTPException(413, 'Repository exceeds the supported file count (20,000).')
                    if private(name):
                        skipped.append({'path': rel, 'reason': 'Sensitive file name'})
                        continue
                    fd = None
                    try:
                        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory_fd)
                        info = os.fstat(fd)
                        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
                            skipped.append({'path': rel, 'reason': 'Non-regular file or larger than 1 MiB'})
                            continue
                        with os.fdopen(fd, 'rb') as source:
                            fd = None
                            raw = source.read(MAX_FILE + 1)
                        if len(raw) > MAX_FILE or b'\0' in raw:
                            raise UnicodeError()
                        text = raw.decode('utf-8')
                        total += len(raw)
                        if total > MAX_BYTES:
                            raise HTTPException(413, 'Repository text exceeds 100 MiB. Select a smaller uploaded repository.')
                        files[rel] = text
                    except (OSError, UnicodeError):
                        skipped.append({'path': rel, 'reason': 'Unreadable, symlink, binary or non-UTF-8 file'})
                    finally:
                        if fd is not None:
                            os.close(fd)
        finally:
            os.close(root)
    except OSError:
        raise HTTPException(409, 'Repository unavailable or changed. Upload or select it again.') from None
    digest = hashlib.sha256(json.dumps([files, skipped], sort_keys=True).encode()).hexdigest()
    return files, skipped, digest


def numbered(text, start=1, count=250):
    lines = text.splitlines()
    end = min(len(lines), start + count - 1)
    return {'start': start, 'end': end, 'total_lines': len(lines),
            'text': '\n'.join(f'{i + 1}: {lines[i]}' for i in range(start - 1, end))[:24000],
            'notice': 'Read another range if the file or output is incomplete.'}


TOOLS = [{'type': 'function', 'function': {'name': name, 'description': description,
          'parameters': {'type': 'object', 'properties': props, 'required': required, 'additionalProperties': False}}}
         for name, description, props, required in [
             ('read_file', 'Read a repository file by its exact relative path. Follow imports and route registrations; paginate long files.',
              {'path': {'type': 'string'}, 'start': {'type': 'integer'}, 'count': {'type': 'integer'}}, ['path']),
             ('search_repo', 'Search literal text across all eligible repository files, including route references and imports.',
              {'query': {'type': 'string'}, 'offset': {'type': 'integer'}}, ['query']),
             ('list_files', 'List repository paths containing a substring; paginate the folder structure.',
              {'query': {'type': 'string'}, 'offset': {'type': 'integer'}}, []),
         ]]


def lookup(files, name, args):
    if not isinstance(args, dict):
        return {'error': 'Expected an arguments object'}
    if name == 'read_file':
        path = args.get('path')
        if not isinstance(path, str) or path not in files:
            return {'error': 'File unavailable. Use an exact path from list_files.'}
        start, count = args.get('start', 1), args.get('count', 250)
        if type(start) is not int or type(count) is not int or start < 1 or not 1 <= count <= 400:
            return {'error': 'start must be positive; count must be 1–400'}
        return {'path': path, **numbered(files[path], start, count)}
    if name not in {'search_repo', 'list_files'}:
        return {'error': 'Unknown read-only tool'}
    query, offset = args.get('query', ''), args.get('offset', 0)
    if not isinstance(query, str) or len(query) > 300 or type(offset) is not int or offset < 0:
        return {'error': 'Invalid query or offset'}
    if name == 'search_repo' and not query.strip():
        return {'error': 'Provide a literal search term'}
    matches, total = [], 0
    for path, content in files.items():
        if name == 'list_files':
            candidates = [path] if query.lower() in path.lower() else []
        else:
            candidates = ({'path': path, 'line': line, 'text': text[:500]}
                          for line, text in enumerate(content.splitlines(), 1) if query.lower() in text.lower())
        for match in candidates:
            if offset <= total < offset + 50:
                matches.append(match)
            total += 1
    return {'matches': matches, 'total': total, 'next_offset': offset + 50 if total > offset + 50 else None}
