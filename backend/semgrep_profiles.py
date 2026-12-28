"""Explicit official rule downloads, private immutable cache, and offline bundle."""
import asyncio
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from urllib.parse import urljoin

import httpx
import yaml

from backend.database import DATA_DIR

MAX_BYTES = 20 * 1024 * 1024
DOWNLOAD_SECONDS = 30
SOURCES = {"default": "https://semgrep.dev/c/p/default", "auto": "https://semgrep.dev/c/auto"}
LABELS = {"default": "Official p/default", "auto": "Official auto", "bundled": "Bundled offline"}
BASELINE = Path(__file__).parent / "semgrep_rules/baseline.yml"
COMMUNITY = BASELINE.parent / "community/njsscan"
_locks = {}


class ProfileError(ValueError):
    """Fixed safe messages: no remote response bodies or private paths."""


def _metadata(config):
    rules = config.get("rules") if isinstance(config, dict) else None
    if not isinstance(rules, list) or not rules:
        raise ProfileError("Rule profile contains no valid rules.")
    languages = set()
    identifiers = set()
    for rule in rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str) or not rule["id"]:
            raise ProfileError("Rule profile contains invalid rule metadata.")
        if rule["id"] in identifiers:
            raise ProfileError("Rule profile contains duplicate rule identifiers.")
        identifiers.add(rule["id"])
        declared = rule.get("languages")
        if not isinstance(declared, list) or not declared or not all(isinstance(x, str) for x in declared):
            raise ProfileError("Rule profile contains invalid language metadata.")
        languages.update(declared)
    if "javascript" in languages:
        languages.add("typescript")
    return len(rules), sorted(languages)


def _decode(raw):
    if len(raw) > MAX_BYTES:
        raise ProfileError("Rule download exceeds the 20 MB limit.")
    try:
        try:
            document = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            document = yaml.safe_load(raw)
        if isinstance(document, dict) and "rules" not in document and "rule_config" in document:
            document = document["rule_config"]
            if isinstance(document, str):
                document = yaml.safe_load(document)
        count, languages = _metadata(document)
        encoded = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if len(encoded) > MAX_BYTES:
            raise ProfileError("Resolved rules exceed the 20 MB limit.")
        return encoded, count, languages
    except ProfileError:
        raise
    except (ValueError, TypeError, RecursionError, yaml.YAMLError):
        raise ProfileError("Official rule service returned an invalid configuration.") from None


@lru_cache(maxsize=1)
def _bundled():
    paths = [BASELINE, *sorted((COMMUNITY / "rules").glob("**/*.yaml")), *sorted((COMMUNITY / "rules").glob("**/*.yml"))]
    rules, digest = [], hashlib.sha256()
    for path in paths:
        content = path.read_bytes()
        digest.update(content)
        rules.extend(yaml.safe_load(content)["rules"])
    count, languages = _metadata({"rules": rules})
    manifest = json.loads((COMMUNITY / "manifest.json").read_text())
    return {"id": "bundled", "label": LABELS["bundled"], "rule_pack": "redledger-web-audit-v2",
            "rule_count": count, "languages": languages,
            "source": f"RedLedger baseline + njsscan {manifest['commit'][:12]} ({manifest['commit_date'].split('T')[0]})",
            "rules_sha256": digest.hexdigest(), "configs": [BASELINE, COMMUNITY / "rules"], "cached": True}


def _directory(profile, create=False):
    root = Path(DATA_DIR)
    for component in ("semgrep-rules", profile):
        root = root / component
        if root.is_symlink():
            raise ProfileError("Rule cache is unsafe. Check private storage permissions.")
        if create:
            root.mkdir(mode=0o700, exist_ok=True)
            root.chmod(0o700)
    return root


def _read(path, limit):
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ProfileError("Rule cache is invalid. Refresh this profile explicitly.")
        data = stream.read(limit + 1)
        if len(data) > limit:
            raise ProfileError("Rule cache exceeds its size limit.")
        return data


def _cached(profile):
    directory = _directory(profile)
    current = directory / "current.json"
    if not current.exists() and not current.is_symlink():
        return None
    try:
        manifest = json.loads(_read(current, 16384))
        digest = manifest["rules_sha256"]
        if manifest.get("format_version") != 1 or manifest.get("id") != profile or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest):
            raise ValueError("manifest")
        path = directory / f"{digest}.json"
        raw = _read(path, MAX_BYTES)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("hash")
        count, languages = _metadata(json.loads(raw))
        return _result(profile, digest, count, languages, path, manifest.get("fetched_at"))
    except ProfileError:
        raise
    except (OSError, ValueError, KeyError, TypeError):
        raise ProfileError("Rule cache integrity check failed. Refresh this profile explicitly.") from None


def _result(profile, digest, count, languages, path, fetched_at):
    name = "p/default" if profile == "default" else "auto"
    return {"id": profile, "label": LABELS[profile], "rule_pack": f"semgrep-{name}@{digest[:16]}",
            "rule_count": count, "languages": languages, "source": SOURCES[profile],
            "rules_sha256": digest, "configs": [path], "cached": True, "fetched_at": fetched_at}


def _atomic(path, data):
    descriptor, temporary = tempfile.mkstemp(prefix=".pending-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


async def _download(profile):
    # No proxy/netrc/auth inheritance, source metadata, or telemetry.
    # Redirects may only select one of these same two fixed HTTPS endpoints.
    try:
        async with asyncio.timeout(DOWNLOAD_SECONDS):
            async with httpx.AsyncClient(timeout=DOWNLOAD_SECONDS, trust_env=False, follow_redirects=False) as client:
                url = SOURCES[profile]
                for _ in range(3):
                    async with client.stream("GET", url, headers={"Accept": "application/json", "User-Agent": "RedLedger-rule-cache/1"}) as response:
                        if response.status_code in {301, 302, 303, 307, 308}:
                            redirect = urljoin(url, response.headers.get("location", ""))
                            if redirect not in SOURCES.values() or redirect == url:
                                raise ProfileError("Official rule service returned an unsupported redirect.")
                            url = redirect
                            continue
                        if response.status_code != 200:
                            raise ProfileError("Official rule download failed. Retry or explicitly choose the bundled profile.")
                        body = bytearray()
                        async for chunk in response.aiter_bytes():
                            body.extend(chunk)
                            if len(body) > MAX_BYTES:
                                raise ProfileError("Rule download exceeds the 20 MB limit.")
                        return bytes(body)
                raise ProfileError("Official rule service returned too many redirects.")
    except (httpx.HTTPError, TimeoutError):
        raise ProfileError("Official rule service is unavailable. Retry or explicitly choose the bundled profile.") from None


async def resolve_profile(profile, refresh=False):
    if profile not in LABELS:
        raise ProfileError("Unknown rule profile.")
    if profile == "bundled":
        return dict(_bundled())
    async with _locks.setdefault(profile, asyncio.Lock()):
        try:
            if not refresh:
                cached = await asyncio.to_thread(_cached, profile)
                if cached:
                    return cached
            raw = await _download(profile)
            encoded, count, languages = await asyncio.to_thread(_decode, raw)
            digest = hashlib.sha256(encoded).hexdigest()
            directory = _directory(profile, create=True)
            path = directory / f"{digest}.json"
            fetched_at = datetime.now(timezone.utc).isoformat()
            # Keep older content-addressed versions for audit/recovery references.
            await asyncio.to_thread(_atomic, path, encoded)
            manifest = {"format_version": 1, "id": profile, "rules_sha256": digest, "fetched_at": fetched_at}
            await asyncio.to_thread(_atomic, directory / "current.json", json.dumps(manifest).encode())
            return _result(profile, digest, count, languages, path, fetched_at)
        except OSError:
            raise ProfileError("Rule cache could not be saved. Check private storage permissions.") from None


def profiles_info():
    result = []
    for profile in LABELS:
        try:
            metadata = dict(_bundled()) if profile == "bundled" else _cached(profile)
        except ProfileError as error:
            metadata = {"error": str(error)}
        if not metadata or not metadata.get("cached"):
            metadata = {"id": profile, "label": LABELS[profile], "rule_pack": None,
                        "rule_count": None, "languages": [], "source": SOURCES.get(profile),
                        "rules_sha256": None, "cached": False, **(metadata or {})}
        metadata.pop("configs", None)
        result.append(metadata)
    return result
