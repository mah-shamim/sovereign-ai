import base64

from app.core.audit_export_signature import verify_export_signature


def test_verifier_rejects_non_object_payload_without_raising():
    assert verify_export_signature([], "not-a-key") == {"valid": False, "status": "invalid"}


def test_verifier_rejects_non_text_signature_value_without_raising():
    payload = {
        "events": [],
        "signature": {
            "algorithm": "Ed25519",
            "key_id": "audit-key-1",
            "payload_sha256": "0" * 64,
            "value": ["not", "base64"],
        },
    }
    result = verify_export_signature(payload, base64.b64encode(b"k" * 32).decode("ascii"))
    assert result == {"valid": False, "status": "payload_digest_mismatch", "key_id": "audit-key-1"}


def test_verifier_rejects_malformed_signature_structure_without_raising():
    public_key = base64.b64encode(b"k" * 32).decode("ascii")
    cases = [
        {"algorithm": "Ed25519", "key_id": [], "payload_sha256": "0" * 64, "value": "AA=="},
        {"algorithm": "Ed25519", "key_id": "audit-key-1", "payload_sha256": [], "value": "AA=="},
        {"algorithm": "Ed25519", "key_id": "audit-key-1", "payload_sha256": "0" * 64, "value": []},
    ]
    for signature in cases:
        result = verify_export_signature({"events": [], "signature": signature}, public_key)
        assert result["valid"] is False
        assert result["status"] == "invalid"


def test_verifier_rejects_non_text_public_key_without_raising():
    payload = {"events": [], "signature": {
        "algorithm": "Ed25519", "key_id": "audit-key-1",
        "payload_sha256": "0" * 64, "value": "AA==",
    }}
    assert verify_export_signature(payload, [])["status"] == "invalid"
