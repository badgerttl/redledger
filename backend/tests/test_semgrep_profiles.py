"""Synthetic HTTP-only fixtures; no repository source or real caches accessed."""
import asyncio
import hashlib
import json
import stat

import httpx
import pytest

from backend import semgrep_profiles as profiles


def config(identifier="synthetic-rule"):
    return {"rules": [{"id": identifier, "languages": ["javascript"], "message": "Synthetic fixture",
                       "severity": "INFO", "pattern": "synthetic_marker(...)"}]}


@pytest.fixture(autouse=True)
def private_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(profiles, "DATA_DIR", str(tmp_path))
    profiles._locks.clear()


def install_http(monkeypatch, handler):
    original = httpx.AsyncClient

    def client(**kwargs):
        assert kwargs["trust_env"] is False
        assert kwargs["follow_redirects"] is False
        return original(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(profiles.httpx, "AsyncClient", client)


def resolve(profile="default", **kwargs):
    return asyncio.run(profiles.resolve_profile(profile, **kwargs))


@pytest.mark.parametrize("shape", ["rules", "wrapped-dict", "wrapped-string", "yaml"])
def test_profile_response_shapes_cache_permissions_and_reuse(monkeypatch, shape):
    calls = []

    def handler(request):
        calls.append(request)
        assert str(request.url) == profiles.SOURCES["default"]
        assert not request.url.query
        assert "authorization" not in request.headers and "cookie" not in request.headers
        document = config()
        if shape == "wrapped-dict":
            document = {"rule_config": document}
        elif shape == "wrapped-string":
            document = {"rule_config": json.dumps(document)}
        elif shape == "yaml":
            return httpx.Response(200, text="rules:\n- id: synthetic-rule\n  languages: [javascript]\n  severity: INFO\n  message: Synthetic fixture\n  pattern: synthetic_marker(...)\n")
        return httpx.Response(200, json=document)

    install_http(monkeypatch, handler)
    metadata = resolve()
    assert metadata["rule_count"] == 1
    assert metadata["languages"] == ["javascript", "typescript"]
    path = metadata["configs"][0]
    assert path.name == metadata["rules_sha256"] + ".json"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == metadata["rules_sha256"]
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE((path.parent / "current.json").stat().st_mode) == 0o600
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    assert resolve() == metadata
    assert len(calls) == 1
    info = profiles.profiles_info()
    assert info[0]["cached"] and info[0]["rule_count"] == 1
    assert not info[1]["cached"] and info[1]["rule_count"] is None
    assert all("configs" not in row for row in info)
    assert len(calls) == 1


def test_refresh_retains_old_snapshot_and_failure_keeps_current(monkeypatch):
    payloads = [config("first"), config("second"), None]

    def handler(request):
        body = payloads.pop(0)
        return httpx.Response(503, text="SYNTHETIC_PRIVATE_REMOTE_ERROR") if body is None else httpx.Response(200, json=body)

    install_http(monkeypatch, handler)
    first = resolve()
    second = resolve(refresh=True)
    assert first["rules_sha256"] != second["rules_sha256"]
    assert first["rule_pack"] != second["rule_pack"]
    assert first["configs"][0].exists()
    with pytest.raises(profiles.ProfileError) as failure:
        resolve(refresh=True)
    assert "SYNTHETIC_PRIVATE" not in str(failure.value)
    assert resolve()["rules_sha256"] == second["rules_sha256"]


def test_corrupt_cache_requires_explicit_refresh(monkeypatch):
    calls = []
    install_http(monkeypatch, lambda request: calls.append(request) or httpx.Response(200, json=config()))
    metadata = resolve()
    metadata["configs"][0].write_text("SYNTHETIC_CORRUPTION")
    with pytest.raises(profiles.ProfileError, match="integrity"):
        resolve()
    assert len(calls) == 1
    assert profiles.profiles_info()[0]["cached"] is False
    assert resolve(refresh=True)["rule_count"] == 1
    assert len(calls) == 2


@pytest.mark.parametrize("body", [{"rules": []}, {"rules": "invalid"}, {"rule_config": "not a config"},
                                   {"rules": [{"id": "bad", "languages": "javascript"}]}])
def test_invalid_response_is_not_cached(monkeypatch, tmp_path, body):
    install_http(monkeypatch, lambda request: httpx.Response(200, json=body))
    with pytest.raises(profiles.ProfileError):
        resolve()
    assert not (tmp_path / "semgrep-rules/default/current.json").exists()


def test_fixed_endpoints_reject_redirect_and_never_fallback(monkeypatch):
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/private"})

    install_http(monkeypatch, handler)
    with pytest.raises(profiles.ProfileError):
        resolve("auto")
    assert len(requests) == 1 and str(requests[0].url) == profiles.SOURCES["auto"]
    with pytest.raises(profiles.ProfileError, match="Unknown"):
        resolve("https://example.invalid/rules")
    assert len(requests) == 1
    assert resolve("bundled")["rule_count"] >= 95


def test_download_limit_and_timeout(monkeypatch):
    monkeypatch.setattr(profiles, "MAX_BYTES", 10)
    install_http(monkeypatch, lambda request: httpx.Response(200, content=b"x" * 11))
    with pytest.raises(profiles.ProfileError, match="limit"):
        resolve()


def test_timeout_is_safe(monkeypatch):
    def handler(request):
        raise httpx.ReadTimeout("SYNTHETIC_PRIVATE_TIMEOUT")

    install_http(monkeypatch, handler)
    with pytest.raises(profiles.ProfileError, match="unavailable") as failure:
        resolve()
    assert "SYNTHETIC_PRIVATE" not in str(failure.value)


def test_auto_follows_only_fixed_official_redirect_preserving_identity(monkeypatch):
    calls = []

    def handler(request):
        calls.append(str(request.url))
        if str(request.url) == profiles.SOURCES["auto"]:
            return httpx.Response(302, headers={"Location": "/c/p/default"})
        return httpx.Response(200, json=config())

    install_http(monkeypatch, handler)
    automatic = resolve("auto")
    default = resolve("default")
    assert calls == [profiles.SOURCES["auto"], profiles.SOURCES["default"], profiles.SOURCES["default"]]
    assert automatic["rules_sha256"] == default["rules_sha256"]
    assert automatic["rule_pack"] != default["rule_pack"]
    assert automatic["source"] == profiles.SOURCES["auto"]


def test_redirect_loop_is_bounded(monkeypatch):
    calls = []

    def handler(request):
        calls.append(request)
        target = "auto" if str(request.url) == profiles.SOURCES["default"] else "default"
        return httpx.Response(302, headers={"Location": profiles.SOURCES[target]})

    install_http(monkeypatch, handler)
    with pytest.raises(profiles.ProfileError, match="too many redirects"):
        resolve()
    assert len(calls) == 3


def test_symlink_cache_is_rejected(monkeypatch, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "semgrep-rules").symlink_to(outside, target_is_directory=True)
    with pytest.raises(profiles.ProfileError, match="unsafe"):
        resolve()
    assert not list(outside.iterdir())
