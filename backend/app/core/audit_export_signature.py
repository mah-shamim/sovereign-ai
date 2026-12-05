"""Ed25519 signing for portable audit export manifests."""
import base64
import hashlib
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def canonical_export_bytes(payload: dict) -> bytes:
    unsigned = {key: value for key, value in payload.items() if key != "signature"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_audit_export(payload: dict, private_key_b64: str, key_id: str) -> dict:
    if not key_id or len(key_id) > 128:
        raise ValueError("A non-empty signing key id (max 128 chars) is required")
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(private_key_b64, validate=True))
    if len(base64.b64decode(private_key_b64, validate=True)) != 32:
        raise ValueError("Ed25519 private key must decode to exactly 32 bytes")
    message = canonical_export_bytes(payload)
    signed = dict(payload)
    signed["signature"] = {
        "algorithm": "Ed25519",
        "key_id": key_id,
        "payload_sha256": hashlib.sha256(message).hexdigest(),
        "value": base64.b64encode(key.sign(message)).decode("ascii"),
    }
    return signed


def verify_export_signature(payload: dict, public_key_b64: str) -> dict:
    signature = payload.get("signature")
    if not isinstance(signature, dict):
        return {"valid": False, "status": "missing"}
    if signature.get("algorithm") != "Ed25519":
        return {"valid": False, "status": "unsupported_algorithm"}
    try:
        raw_key = base64.b64decode(public_key_b64, validate=True)
        if len(raw_key) != 32:
            raise ValueError("Ed25519 public key must decode to exactly 32 bytes")
        message = canonical_export_bytes(payload)
        digest = hashlib.sha256(message).hexdigest()
        if digest != signature.get("payload_sha256"):
            return {"valid": False, "status": "payload_digest_mismatch", "key_id": signature.get("key_id")}
        Ed25519PublicKey.from_public_bytes(raw_key).verify(
            base64.b64decode(signature["value"], validate=True), message
        )
        return {"valid": True, "status": "verified", "key_id": signature.get("key_id")}
    except (ValueError, KeyError, InvalidSignature):
        return {"valid": False, "status": "invalid", "key_id": signature.get("key_id")}
