import hashlib
import json

from app.core.audit_export import verify_audit_export


def _event(previous_hash=None, event_id=1):
    row = {
        "id": event_id, "tenant_id": "bank-a", "actor": "analyst-1",
        "action": "account.viewed", "details": {"account_ref": "masked-123"},
        "previous_hash": previous_hash, "event_hash": None,
        "request_id": "req-1", "created_at": "2026-01-01T00:00:00+00:00",
    }
    payload = json.dumps(row["details"], sort_keys=True, separators=(",", ":"), default=str)
    material = "|".join([
        str(previous_hash or ""), row["tenant_id"], row["actor"], row["action"],
        row["created_at"], payload, row["request_id"],
    ])
    row["event_hash"] = hashlib.sha256(material.encode()).hexdigest()
    return row


def test_portable_audit_export_verifies_chain():
    first = _event()
    second = _event(first["event_hash"], 2)
    result = verify_audit_export({
        "format": "sovereign-ai-audit-export-v1", "tenant_id": "bank-a",
        "chain_anchor": None, "events": [first, second],
    })
    assert result["valid"] is True
    assert result["events_checked"] == 2
    assert result["last_verified_hash"] == second["event_hash"]


def test_portable_audit_export_detects_tampered_payload():
    first = _event()
    first["details"]["account_ref"] = "changed"
    result = verify_audit_export({"chain_anchor": None, "events": [first]})
    assert result["valid"] is False
    assert result["failure"]["reason"] == "event_hash_mismatch"


def test_portable_audit_export_supports_chained_pages():
    first = _event()
    second = _event(first["event_hash"], 2)
    result = verify_audit_export({"chain_anchor": first["event_hash"], "events": [second]})
    assert result["valid"] is True
    assert result["events_checked"] == 1


def test_portable_audit_export_reports_legacy_unhashed_prefix():
    legacy = {
        "id": 1, "tenant_id": "bank-a", "actor": "legacy", "action": "old.event",
        "details": {}, "previous_hash": None, "event_hash": None,
        "request_id": None, "created_at": "2025-01-01T00:00:00+00:00",
    }
    result = verify_audit_export({"chain_anchor": None, "events": [legacy]})
    assert result["valid"] is None
    assert result["status"] == "legacy_only"
    assert result["legacy_unhashed_events"] == 1
