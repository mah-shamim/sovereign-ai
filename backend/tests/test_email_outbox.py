import base64
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest


def _key():
    return base64.b64encode(b"e" * 32).decode()


def test_email_outbox_encrypts_recipient_and_reset_url(monkeypatch):
    from app.services import email_outbox

    monkeypatch.setattr(email_outbox, "settings", SimpleNamespace(email_outbox_encryption_key=_key()))
    payload = {
        "recipient": "private.person@example.test",
        "reset_url": "https://app.example.test/?token=high-entropy-reset-secret",
    }
    encrypted = email_outbox.encrypt_email_payload("message-1", "tenant-1", payload)
    assert payload["recipient"].encode() not in encrypted
    assert b"high-entropy-reset-secret" not in encrypted
    assert email_outbox.decrypt_email_payload("message-1", "tenant-1", encrypted) == payload
    with pytest.raises(Exception):
        email_outbox.decrypt_email_payload("message-1", "tenant-2", encrypted)
    with pytest.raises(Exception):
        email_outbox.decrypt_email_payload("message-2", "tenant-1", encrypted)


def test_email_outbox_rejects_tampered_ciphertext(monkeypatch):
    from app.services import email_outbox

    monkeypatch.setattr(email_outbox, "settings", SimpleNamespace(email_outbox_encryption_key=_key()))
    encrypted = email_outbox.encrypt_email_payload(
        "message-1", "tenant-1",
        {"recipient": "private@example.test", "reset_url": "https://app.example.test/?token=secret"},
    )
    tampered = encrypted[:-1] + bytes([encrypted[-1] ^ 1])
    with pytest.raises(Exception):
        email_outbox.decrypt_email_payload("message-1", "tenant-1", tampered)


class FakeDB:
    def __init__(self):
        self.calls = []

    def execute(self, statement, params=None):
        self.calls.append((str(statement), params or {}))
        return SimpleNamespace(first=lambda: None)


def test_email_worker_marks_success_and_clears_sensitive_ciphertext(monkeypatch):
    from app.services import email_worker

    db = FakeDB()
    events = []
    sent = []
    @contextmanager
    def fake_session(tenant):
        yield db

    monkeypatch.setattr(email_worker, "db_session", fake_session)
    monkeypatch.setattr(email_worker, "is_reset_token_active", lambda *args: True)
    monkeypatch.setattr(email_worker, "is_reset_token_active", lambda *args: True)
    monkeypatch.setattr(email_worker, "send_password_reset_email",
                        lambda recipient, url: sent.append((recipient, url)))
    monkeypatch.setattr(email_worker, "audit_event",
                        lambda *args, **kwargs: events.append((args, kwargs)))
    job = {
        "id": "message-1", "tenant_id": "tenant-1", "user_id": "user-1",
        "reset_token_id": "token-1", "payload_ciphertext": b"encrypted", "attempts": 1, "max_attempts": 8,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
    }
    monkeypatch.setattr(email_worker, "decrypt_email_payload", lambda *args: {
        "recipient": "private@example.test", "reset_url": "https://app.example.test/?token=secret"
    })
    assert email_worker.process_email(job) is True
    assert sent == [("private@example.test", "https://app.example.test/?token=secret")]
    assert "status='sent'" in db.calls[0][0]
    assert db.calls[0][1]["empty"] == b""
    assert events[0][0][0] == "auth.password_reset.email_sent"


def test_email_worker_retries_with_sanitized_error(monkeypatch):
    from app.services import email_worker

    db = FakeDB()
    @contextmanager
    def fake_session(tenant):
        yield db

    monkeypatch.setattr(email_worker, "db_session", fake_session)
    monkeypatch.setattr(email_worker, "is_reset_token_active", lambda *args: True)
    monkeypatch.setattr(email_worker, "decrypt_email_payload",
                        lambda *args: {"recipient": "private@example.test", "reset_url": "https://example.test"})
    def fail(*args):
        raise RuntimeError("SMTP rejected private@example.test and reset-token-secret")
    monkeypatch.setattr(email_worker, "send_password_reset_email", fail)
    monkeypatch.setattr(email_worker, "audit_event", lambda *args, **kwargs: None)
    job = {
        "id": "message-2", "tenant_id": "tenant-1", "user_id": "user-1",
        "reset_token_id": "token-2", "payload_ciphertext": b"encrypted", "attempts": 1, "max_attempts": 8,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
    }
    assert email_worker.process_email(job) is False
    statement, params = db.calls[0]
    assert "status=:status" in statement
    assert params["status"] == "queued"
    assert params["error"] == "RuntimeError"
    assert "private@example.test" not in params["error"]
    assert "reset-token-secret" not in params["error"]


def test_email_worker_does_not_send_expired_reset_links(monkeypatch):
    from app.services import email_worker

    db = FakeDB()
    events = []
    sent = []
    @contextmanager
    def fake_session(tenant):
        yield db

    monkeypatch.setattr(email_worker, "db_session", fake_session)
    monkeypatch.setattr(email_worker, "is_reset_token_active", lambda *args: True)
    monkeypatch.setattr(email_worker, "send_password_reset_email",
                        lambda *args: sent.append(args))
    monkeypatch.setattr(email_worker, "audit_event",
                        lambda *args, **kwargs: events.append(args))
    job = {
        "id": "message-3", "tenant_id": "tenant-1", "user_id": "user-1",
        "reset_token_id": "token-3", "payload_ciphertext": b"encrypted", "attempts": 2, "max_attempts": 8,
        "expires_at": datetime.now(timezone.utc) - timedelta(seconds=1),
    }
    assert email_worker.process_email(job) is False
    assert sent == []
    assert "status='failed'" in db.calls[0][0]
    assert db.calls[0][1]["empty"] == b""
    assert events[0][0] == "auth.password_reset.email_expired"


def test_email_worker_clears_ciphertext_after_terminal_failure(monkeypatch):
    from app.services import email_worker

    db = FakeDB()
    events = []
    @contextmanager
    def fake_session(tenant):
        yield db

    monkeypatch.setattr(email_worker, "db_session", fake_session)
    monkeypatch.setattr(email_worker, "is_reset_token_active", lambda *args: True)
    monkeypatch.setattr(email_worker, "decrypt_email_payload", lambda *args: {
        "recipient": "private@example.test", "reset_url": "https://example.test"
    })
    monkeypatch.setattr(email_worker, "send_password_reset_email",
                        lambda *args: (_ for _ in ()).throw(ConnectionError("private data")))
    monkeypatch.setattr(email_worker, "audit_event",
                        lambda *args, **kwargs: events.append(args))
    job = {
        "id": "message-4", "tenant_id": "tenant-1", "user_id": "user-1",
        "reset_token_id": "token-4", "payload_ciphertext": b"encrypted", "attempts": 8, "max_attempts": 8,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
    }
    assert email_worker.process_email(job) is False
    statement, params = db.calls[0]
    assert params["status"] == "failed"
    assert params["empty"] == b""
    assert params["error"] == "ConnectionError"
    assert events[0][0] == "auth.password_reset.email_failed"


def test_email_worker_cancels_message_for_invalidated_reset_token(monkeypatch):
    from app.services import email_worker

    db = FakeDB()
    events = []
    sent = []
    @contextmanager
    def fake_session(tenant):
        yield db

    monkeypatch.setattr(email_worker, "db_session", fake_session)
    monkeypatch.setattr(email_worker, "is_reset_token_active", lambda *args: False)
    monkeypatch.setattr(email_worker, "send_password_reset_email", lambda *args: sent.append(args))
    monkeypatch.setattr(email_worker, "audit_event", lambda *args, **kwargs: events.append(args))
    job = {
        "id": "message-5", "tenant_id": "tenant-1", "user_id": "user-1",
        "reset_token_id": "token-5", "payload_ciphertext": b"encrypted",
        "attempts": 1, "max_attempts": 8,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=10),
    }
    assert email_worker.process_email(job) is False
    assert sent == []
    assert "ResetTokenInactive" in db.calls[0][0]
    assert db.calls[0][1]["empty"] == b""
    assert events[0][0] == "auth.password_reset.email_cancelled"
