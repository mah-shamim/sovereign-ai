import base64
import hashlib

from app.core.audit_export_signature import canonical_export_bytes, verify_export_signature


def test_verifier_rejects_non_object_payload_without_raising():
    assert verify_export_signature([], "not-a-key") == {"valid": False, "status": "invalid"}


def test_verifier_rejects_non_text_signature_value_without_raising():
    unsigned = {"events": []}
    payload = {
        **unsigned,
        "signature": {
            "algorithm": "Ed25519",
            "key_id": "audit-key-1",
            "payload_sha256": hashlib.sha256(canonical_export_bytes(unsigned)).hexdigest(),
            "value": ["not", "base64"],
        },
    }
    result = verify_export_signature(payload, base64.b64encode(b"k" * 32).decode("ascii"))
    assert result == {"valid": False, "status": "invalid", "key_id": "audit-key-1"}


def test_verifier_rejects_malformed_signature_structure_without_raising():
    public_key = base64.b64encode(b"k" * 32).decode("ascii")
    digest = hashlib.sha256(canonical_export_bytes({"events": []})).hexdigest()
    cases = [
        {"algorithm": "Ed25519", "key_id": [], "payload_sha256": digest, "value": "AA=="},
        {"algorithm": "Ed25519", "key_id": "audit-key-1", "payload_sha256": [], "value": "AA=="},
        {"algorithm": "Ed25519", "key_id": "audit-key-1", "payload_sha256": digest, "value": []},
    ]
    for signature in cases:
        result = verify_export_signature({"events": [], "signature": signature}, public_key)
        assert result["valid"] is False
        assert result["status"] == "invalid"


def test_verifier_rejects_non_text_public_key_without_raising():
    payload = {"events": [], "signature": {
        "algorithm": "Ed25519", "key_id": "audit-key-1",
        "payload_sha256": hashlib.sha256(canonical_export_bytes({"events": []})).hexdigest(),
        "value": "AA==",
    }}
    assert verify_export_signature(payload, [])["status"] == "invalid"
