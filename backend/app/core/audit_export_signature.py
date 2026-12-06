"""Ed25519 signing for portable audit export manifests."""
import base64
import hashlib
import json
import re

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


def canonical_export_bytes(payload: dict) -> bytes:
    if not isinstance(payload, dict):
        raise ValueError("Audit export payload must be an object")
    unsigned = {key: value for key, value in payload.items() if key != "signature"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sign_audit_export(payload: dict, private_key_b64: str, key_id: str) -> dict:
    if not isinstance(key_id, str) or not key_id.strip() or len(key_id) > 128:
        raise ValueError("A non-empty signing key id (max 128 chars) is required")
    raw_key = base64.b64decode(private_key_b64, validate=True)
    if len(raw_key) != 32:
        raise ValueError("Ed25519 private key must decode to exactly 32 bytes")
    key = Ed25519PrivateKey.from_private_bytes(raw_key)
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
    if not isinstance(payload, dict):
        return {"valid": False, "status": "invalid"}
    signature = payload.get("signature")
    if not isinstance(signature, dict):
        return {"valid": False, "status": "missing"}
    if signature.get("algorithm") != "Ed25519":
        return {"valid": False, "status": "unsupported_algorithm"}
    key_id = signature.get("key_id")
    if not isinstance(key_id, str) or not key_id or len(key_id) > 128:
        return {"valid": False, "status": "invalid"}
    try:
        raw_key = base64.b64decode(public_key_b64, validate=True)
        if len(raw_key) != 32:
            raise ValueError("Ed25519 public key must decode to exactly 32 bytes")
        message = canonical_export_bytes(payload)
        digest = hashlib.sha256(message).hexdigest()
        declared_digest = signature.get("payload_sha256")
        if not isinstance(declared_digest, str) or not re.fullmatch(r"[a-f0-9]{64}", declared_digest):
            return {"valid": False, "status": "invalid", "key_id": key_id}
        if not hmac_compare_digest(digest, declared_digest):
            return {"valid": False, "status": "payload_digest_mismatch", "key_id": key_id}
        encoded_signature = signature.get("value")
        if not isinstance(encoded_signature, str):
            raise ValueError("Signature value must be base64 text")
        raw_signature = base64.b64decode(encoded_signature, validate=True)
        if len(raw_signature) != 64:
            raise ValueError("Ed25519 signature must be exactly 64 bytes")
        Ed25519PublicKey.from_public_bytes(raw_key).verify(raw_signature, message)
        return {"valid": True, "status": "verified", "key_id": key_id}
    except (ValueError, TypeError, KeyError, InvalidSignature, UnicodeError):
        return {"valid": False, "status": "invalid", "key_id": key_id}


def hmac_compare_digest(left: str, right: str) -> bool:
    """Constant-time comparison for the public manifest digest."""
    import hmac
    return hmac.compare_digest(left, right)
