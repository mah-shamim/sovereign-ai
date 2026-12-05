from types import SimpleNamespace
import pytest


def test_audit_delivery_requires_https(monkeypatch):
    from app.services import audit_delivery_worker as worker
    monkeypatch.setattr(worker, "settings", SimpleNamespace(audit_siem_webhook_url="http://bad.example"))
    with pytest.raises(RuntimeError, match="HTTPS"):
        worker._endpoint()


def test_audit_delivery_requires_signing_key(monkeypatch):
    from app.services import audit_delivery_worker as worker
    monkeypatch.setattr(worker, "settings", SimpleNamespace(
        audit_siem_webhook_url="https://siem.example/ingest",
        audit_export_signing_private_key="", audit_export_signing_key_id="",
    ))
    with pytest.raises(RuntimeError, match="signing"):
        worker.deliver({"job": {"tenant_id":"t1","id":"d1","event_id":1,"attempts":1,"max_attempts":12},
                      "event": {"created_at":"2026-01-01T00:00:00Z"}})


def test_audit_event_atomically_queues_delivery():
    from app.core import audit
    class Result:
        def scalar(self): return None
        def scalar_one(self): return 42
    class FakeDB:
        def __init__(self): self.calls=[]
        def execute(self, statement, params=None):
            self.calls.append((str(statement),params or {}))
            return Result()
    db=FakeDB()
    audit.audit_event("test.action","actor-1","tenant-1",{"ok":True},db=db)
    assert any("INSERT INTO audit_events" in sql and "RETURNING id" in sql for sql,_ in db.calls)
    assert any("INSERT INTO audit_delivery_outbox" in sql for sql,_ in db.calls)
