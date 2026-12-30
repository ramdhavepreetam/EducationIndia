"""Unit tests for Phase 3 ops hardening: /health DB+JWKS check, security headers, and 500 CORS safety."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.shared.exceptions import _cors_headers


def _fake_session_ctx(should_fail: bool = False):
    session = AsyncMock()
    if should_fail:
        session.execute.side_effect = RuntimeError("DB unreachable")
    ctx = MagicMock()
    ctx.__aenter__ = AsyncMock(return_value=session)
    ctx.__aexit__ = AsyncMock(return_value=False)
    return ctx


def test_health_ok_returns_db_and_jwks_and_security_headers():
    with patch("app.main.AsyncSessionLocal", return_value=_fake_session_ctx(False)), \
         patch("app.main.has_jwks_keys", return_value=True):
        client = TestClient(app)
        resp = client.get("/health")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["jwks_loaded"] is True
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert resp.headers.get("X-Request-ID")


def test_health_returns_503_when_db_unreachable():
    with patch("app.main.AsyncSessionLocal", return_value=_fake_session_ctx(True)), \
         patch("app.main.has_jwks_keys", return_value=False):
        client = TestClient(app)
        resp = client.get("/health")

    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["db"] == "error"


def test_error_cors_headers_never_emit_wildcard_with_credentials(monkeypatch):
    from app.shared import exceptions as exc_mod

    monkeypatch.setattr(exc_mod.settings, "FRONTEND_URL", "https://scholarpath-app.web.app")
    monkeypatch.setattr(exc_mod.settings, "DEBUG", False)
    monkeypatch.setattr(exc_mod.settings, "TENANT_ROOT_DOMAIN", "scholarpath.in")

    evil_req = MagicMock(headers={"origin": "https://evil.example.com"})
    assert _cors_headers(evil_req) == {}

    good_req = MagicMock(headers={"origin": "https://scholarpath-app.web.app"})
    assert _cors_headers(good_req)["Access-Control-Allow-Origin"] == "https://scholarpath-app.web.app"

    school_req = MagicMock(headers={"origin": "https://demo-school.scholarpath.in"})
    assert _cors_headers(school_req)["Access-Control-Allow-Origin"] == "https://demo-school.scholarpath.in"
