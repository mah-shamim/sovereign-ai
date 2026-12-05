import base64

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption

from app.core.audit_export_signature import sign_audit_export, verify_export_signature


def _keys():
    private = Ed25519PrivateKey.generate()
    private_raw = private.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption())
    public_raw = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return base64.b64encode(private_raw).decode(), base64.b64encode(public_raw).decode()


def test_signed_export_manifest_verifies():
    private, public = _keys()
    signed = sign_audit_export({"format": "sovereign-ai-audit-export-v1", "tenant_id": "bank-a", "events": []}, private, "audit-2026-01")
    result = verify_export_signature(signed, public)
    assert result == {"valid": True, "status": "verified", "key_id": "audit-2026-01"}


def test_signed_export_detects_payload_change():
    private, public = _keys()
    signed = sign_audit_export({"format": "sovereign-ai-audit-export-v1", "tenant_id": "bank-a", "events": []}, private, "key-1")
    signed["tenant_id"] = "bank-b"
    assert verify_export_signature(signed, public)["status"] == "payload_digest_mismatch"


def test_signed_export_rejects_wrong_public_key():
    private, _ = _keys()
    _, wrong_public = _keys()
    signed = sign_audit_export({"events": []}, private, "key-1")
    assert verify_export_signature(signed, wrong_public)["status"] == "invalid"


def test_signing_rejects_bad_private_key_length():
    with pytest.raises(ValueError):
        sign_audit_export({"events": []}, base64.b64encode(b"short").decode(), "key-1")
