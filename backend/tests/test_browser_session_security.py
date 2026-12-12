import pytest
from fastapi import HTTPException, Response
from pydantic import ValidationError
from types import SimpleNamespace

from app import main


def test_browser_session_rejects_untrusted_origin(monkeypatch):
    monkeypatch.setattr(main, "settings", SimpleNamespace(cors_origins=("http://localhost:3000",)))
    request = SimpleNamespace(headers={"origin": "https://attacker.example"})
    with pytest.raises(HTTPException) as exc:
        main._check_session_origin(request)
    assert exc.value.status_code == 403


def test_browser_session_allows_configured_origin(monkeypatch):
    monkeypatch.setattr(main, "settings", SimpleNamespace(cors_origins=("http://localhost:3000",)))
    request = SimpleNamespace(headers={"origin": "http://localhost:3000"})
    main._check_session_origin(request)


def test_refresh_cookie_is_http_only_lax_and_scoped(monkeypatch):
    monkeypatch.setattr(main, "settings", SimpleNamespace(
        environment="development", api_prefix="/api/v1"
    ))
    response = Response()
    main._session_cookie(response, "opaque-refresh-secret", 3600)
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/api/v1/auth/session" in cookie
    assert "secure" not in cookie


def test_production_refresh_cookie_requires_secure_flag(monkeypatch):
    monkeypatch.setattr(main, "settings", SimpleNamespace(
        environment="production", api_prefix="/api/v1"
    ))
    response = Response()
    main._session_cookie(response, "opaque-refresh-secret", 3600)
    assert "secure" in response.headers["set-cookie"].lower()


def test_password_change_requires_sixteen_character_new_password():
    with pytest.raises(ValidationError):
        main.PasswordChangeIn(current_password="current-password", new_password="short")
    payload = main.PasswordChangeIn(
        current_password="current-password",
        new_password="new-strong-password-2026",
    )
    assert len(payload.new_password) >= 16
