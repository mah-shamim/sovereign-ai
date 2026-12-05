from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest


class FakeResult:
    def __init__(self, rows=None):
        self._rows = rows or []

    def mappings(self):
        return self

    def all(self):
        return self._rows

    def first(self):
        return self._rows[0] if self._rows else None


class FakeDB:
    def __init__(self, rows=None):
        self.rows = rows or []
        self.calls = []

    def execute(self, statement, params):
        self.calls.append((str(statement), params))
        return FakeResult(self.rows)


def test_password_reset_rate_limit_uses_hmac_keys_and_atomic_lockout(monkeypatch):
    from app.core import password_reset

    monkeypatch.setattr(password_reset, "settings", SimpleNamespace(jwt_secret="x" * 40))
    email_key, ip_key = password_reset.request_keys("Admin@Example.test", "192.0.2.10")
    assert len(email_key) == 64 and len(ip_key) == 64
    assert email_key != "Admin@Example.test"
    assert email_key == password_reset.request_keys("admin@example.test", "192.0.2.10")[0]

    now = datetime.now(timezone.utc)
    db = FakeDB([{
        "attempts": 3,
        "window_started_at": now - timedelta(minutes=5),
        "locked_until": now + timedelta(minutes=55),
    }])
    assert password_reset.record_attempts(db, [email_key], password_reset.REQUEST_LIMIT, now=now)


def test_password_reset_attempts_are_atomically_upserted_with_bound_parameters(monkeypatch):
    from app.core import password_reset

    monkeypatch.setattr(password_reset, "settings", SimpleNamespace(jwt_secret="y" * 40))
    keys = password_reset.request_keys("user@example.test", "198.51.100.7")
    db = FakeDB()
    assert not password_reset.record_attempts(db, list(keys), password_reset.REQUEST_LIMIT)
    assert len(db.calls) == 3
    upserts = [call for call in db.calls if "ON CONFLICT" in call[0]]
    assert len(upserts) == 2
    assert all("RETURNING attempts,locked_until" in call[0] for call in upserts)
    assert {call[1]["key"] for call in upserts} == set(keys)


def test_password_reset_email_uses_starttls_and_never_returns_token(monkeypatch):
    from app.services import mailer

    captured = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            captured["connection"] = (host, port, timeout)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def ehlo(self):
            captured["ehlo"] = True

        def starttls(self, context):
            captured["tls"] = context

        def login(self, username, password):
            captured["login"] = (username, password)

        def send_message(self, message):
            captured["message"] = message

    monkeypatch.setattr(mailer, "settings", SimpleNamespace(
        app_name="Sovereign AI", smtp_host="smtp.example.test", smtp_port=587,
        smtp_username="mailer", smtp_password="secret", smtp_from="no-reply@example.test",
        smtp_use_ssl=False, password_reset_minutes=30,
    ))
    monkeypatch.setattr(mailer.smtplib, "SMTP", FakeSMTP)

    mailer.send_password_reset_email(
        "person@example.test", "https://app.example.test/reset?token=one-time"
    )
    assert captured["connection"] == ("smtp.example.test", 587, 10)
    assert captured["tls"] is not None
    assert captured["login"] == ("mailer", "secret")
    assert "https://app.example.test/reset?token=one-time" in captured["message"].get_content()


def test_password_reset_email_fails_closed_without_smtp(monkeypatch):
    from app.services import mailer

    monkeypatch.setattr(mailer, "settings", SimpleNamespace(
        smtp_host="", smtp_from="", app_name="Sovereign AI",
        password_reset_minutes=30, smtp_port=587, smtp_username="",
        smtp_password="", smtp_use_ssl=False,
    ))
    with pytest.raises(RuntimeError, match="not configured"):
        mailer.send_password_reset_email("person@example.test", "https://example.test/reset")
