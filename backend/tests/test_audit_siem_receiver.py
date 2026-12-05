import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.core.audit_export_signature import sign_audit_export
from app.services.audit_siem_receiver import (
    DeliveryLedger, DeliveryRejected, IdempotencyConflict, verify_delivery,
)


def make_delivery():
    private = Ed25519PrivateKey.generate()
    private_raw = private.private_bytes_raw()
    public_raw = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    payload = {
        "format": "sovereign-ai-audit-event-v1",
        "delivery_id": "delivery-123",
        "tenant_id": "bank-a",
        "event": {"id": 42, "tenant_id": "bank-a", "actor": "user-1", "action": "login",
                  "details": {"ok": True}, "previous_hash": None, "event_hash": "abc",
                  "request_id": "req-1", "created_at": "2026-12-06T00:00:00+00:00"},
    }
    signed = sign_audit_export(payload, base64.b64encode(private_raw).decode(), "audit-key-1")
    keys = {"audit-key-1": base64.b64encode(public_raw).decode()}
    return signed, keys, "sovereign-audit-bank-a-42"


def test_receiver_verifies_trusted_ed25519_signature():
    payload, keys, idem = make_delivery()
    verified = verify_delivery(payload, keys, idem)
    assert verified["tenant_id"] == "bank-a"
    assert verified["event_id"] == "42"
    assert verified["key_id"] == "audit-key-1"


def test_receiver_rejects_unknown_key_and_bad_idempotency_key():
    payload, keys, idem = make_delivery()
    with pytest.raises(DeliveryRejected, match="untrusted"):
        verify_delivery(payload, {}, idem)
    with pytest.raises(DeliveryRejected, match="idempotency"):
        verify_delivery(payload, keys, "wrong-key")


def test_receiver_rejects_tampered_payload():
    payload, keys, idem = make_delivery()
    payload["event"]["action"] = "tampered"
    with pytest.raises(DeliveryRejected, match="signature"):
        verify_delivery(payload, keys, idem)


def test_receiver_ledger_accepts_once_and_deduplicates(tmp_path):
    payload, keys, idem = make_delivery()
    verified = verify_delivery(payload, keys, idem)
    ledger = DeliveryLedger(str(tmp_path / "receiver.sqlite3"))
    assert ledger.accept(verified)["status"] == "accepted"
    assert ledger.accept(verified)["status"] == "duplicate"


def test_receiver_ledger_rejects_same_key_with_different_payload(tmp_path):
    payload, keys, idem = make_delivery()
    first = verify_delivery(payload, keys, idem)
    changed = dict(first, payload_sha256="f" * 64)
    ledger = DeliveryLedger(str(tmp_path / "receiver.sqlite3"))
    ledger.accept(first)
    with pytest.raises(IdempotencyConflict):
        ledger.accept(changed)
