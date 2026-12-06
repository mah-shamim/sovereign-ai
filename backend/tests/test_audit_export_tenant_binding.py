import hashlib
import json

from app.core.audit_export import verify_audit_export


def _event(tenant="bank-a", previous=None, event_id=1):
    row = {
        "id": event_id, "tenant_id": tenant, "actor": "analyst",
        "action": "record.read", "details": {"ref": "masked"},
        "previous_hash": previous, "event_hash": None,
        "request_id": "req-a", "created_at": "2026-01-01T00:00:00+00:00",
    }
    details = json.dumps(row["details"], sort_keys=True, separators=(",", ":"), default=str)
    material = "|".join([
        str(previous or ""), tenant, row["actor"], row["action"],
        row["created_at"], details, row["request_id"],
    ])
    row["event_hash"] = hashlib.sha256(material.encode()).hexdigest()
    return row


def test_export_rejects_validly_hashed_cross_tenant_event():
    event = _event(tenant="bank-b")
    result = verify_audit_export({
        "tenant_id": "bank-a", "chain_anchor": None, "events": [event],
    })
    assert result["valid"] is False
    assert result["failure"]["reason"] == "tenant_mismatch"


def test_export_rejects_non_object_event_without_crashing():
    result = verify_audit_export({"tenant_id": "bank-a", "events": [None]})
    assert result["valid"] is False
    assert result["failure"]["reason"] == "event_not_object"


def test_export_rejects_malformed_anchor():
    result = verify_audit_export({"tenant_id": "bank-a", "chain_anchor": "not-a-hash", "events": []})
    assert result["valid"] is False
    assert result["status"] == "invalid_export"


def test_export_accepts_matching_tenant_and_reports_tenant():
    event = _event()
    result = verify_audit_export({"tenant_id": "bank-a", "chain_anchor": None, "events": [event]})
    assert result["valid"] is True
    assert result["tenant_id"] == "bank-a"
    assert result["events_checked"] == 1
