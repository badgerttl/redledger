from backend.tests.client import TestClient
from backend.main import app


def test_ai_requires_explicit_opt_in_even_with_provider_configured(monkeypatch):
    from backend.routers import assistant
    monkeypatch.delenv("REDLEDGER_AI_ENABLED", raising=False)
    monkeypatch.setenv("LLM_PROXY_URL", "http://synthetic-provider.invalid")
    def network_forbidden(*args, **kwargs):
        raise AssertionError("AI must not contact a provider without opt-in")
    monkeypatch.setattr(assistant.httpx, "AsyncClient", network_forbidden)
    with TestClient(app) as client:
        response = client.get("/api/assistant/models")
        assert response.status_code == 200
        assert response.json()["data"] == []
        response = client.post("/api/assistant/chat", json={"model": "synthetic", "messages": [{"role": "user", "content": "Synthetic only"}]})
        assert response.status_code == 503


def test_untrusted_origin_is_not_granted_cors_access():
    with TestClient(app) as client:
        response = client.options("/api/engagements", headers={"Origin": "https://synthetic-untrusted.invalid", "Access-Control-Request-Method": "GET"})
        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers


def test_spa_cannot_serve_files_outside_frontend(monkeypatch, tmp_path):
    import backend.main as main
    import pytest
    if not hasattr(main, "serve_spa"):
        pytest.skip("Build frontend to exercise the production SPA route")
    public = tmp_path / "public"
    public.mkdir()
    (public / "index.html").write_text("Synthetic SPA")
    (tmp_path / "private.txt").write_text("SYNTHETIC_PRIVATE_CONTENT")
    monkeypatch.setattr(main, "FRONTEND_DIR", public)
    with TestClient(app) as client:
        response = client.get("/..%2Fprivate.txt")
        assert response.status_code == 404
        assert "SYNTHETIC_PRIVATE_CONTENT" not in response.text


def test_access_log_query_redaction():
    import logging
    from backend.logging_security import RedactQueryStrings
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %s',
        ('synthetic-client', 'GET', '/api/auth/oidc/callback?code=SYNTHETIC_SECRET', '1.1', 303), None)
    RedactQueryStrings().filter(record)
    assert 'SYNTHETIC_SECRET' not in record.getMessage()
    assert '/api/auth/oidc/callback' in record.getMessage()
