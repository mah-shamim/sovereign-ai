"""Encrypted, private quarantine for malware-positive uploads.

Evidence is encrypted at rest with AES-256-GCM before being passed to the
configured filesystem or S3-compatible storage adapter. The API exposes
metadata only; there is intentionally no download or automatic release route.
"""
import base64
import hashlib
import os
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.object_storage import get_quarantine_store, ObjectStorageUnavailable


class QuarantineUnavailable(Exception):
    """Quarantine storage or encryption is not safely configured."""


def _key(encoded: str) -> bytes:
    try:
        value = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise QuarantineUnavailable("Quarantine encryption key is not valid base64") from exc
    if len(value) != 32:
        raise QuarantineUnavailable("Quarantine encryption key must decode to exactly 32 bytes")
    return value


def _safe_id(value: str) -> str:
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise QuarantineUnavailable("Invalid quarantine evidence identifier") from exc


def store_evidence(raw: bytes, tenant_id: str, storage_dir: str, key_b64: str) -> tuple[str, str]:
    """Encrypt and persist evidence; return (evidence_id, plaintext_sha256)."""
    if not raw:
        raise QuarantineUnavailable("Refusing to quarantine an empty upload")
    key = _key(key_b64)
    evidence_id = str(uuid4())
    storage_key = evidence_id + ".sqa"
    nonce = os.urandom(12)
    aad = f"sovereign-quarantine:v1:{tenant_id}:{evidence_id}".encode()
    encrypted = b"SQA1" + nonce + AESGCM(key).encrypt(nonce, raw, aad)
    try:
        get_quarantine_store(storage_dir).put(tenant_id, storage_key, encrypted)
    except ObjectStorageUnavailable as exc:
        raise QuarantineUnavailable(str(exc)) from exc
    except Exception as exc:
        raise QuarantineUnavailable("Encrypted quarantine storage is unavailable") from exc
    return evidence_id, hashlib.sha256(raw).hexdigest()


def delete_evidence(evidence_id: str, tenant_id: str, storage_dir: str) -> bool:
    safe_id = _safe_id(evidence_id)
    try:
        return get_quarantine_store(storage_dir).delete(tenant_id, safe_id + ".sqa")
    except ObjectStorageUnavailable as exc:
        raise QuarantineUnavailable(str(exc)) from exc


def _read_evidence(evidence_id: str, tenant_id: str, storage_dir: str, key_b64: str) -> bytes:
    """Internal integrity-verification helper; not exposed as an HTTP download."""
    safe_id = _safe_id(evidence_id)
    try:
        payload = get_quarantine_store(storage_dir).get(tenant_id, safe_id + ".sqa")
        if len(payload) < 4 + 12 + 16 or payload[:4] != b"SQA1":
            raise QuarantineUnavailable("Quarantine evidence envelope is invalid")
        nonce, ciphertext = payload[4:16], payload[16:]
        aad = f"sovereign-quarantine:v1:{tenant_id}:{safe_id}".encode()
        return AESGCM(_key(key_b64)).decrypt(nonce, ciphertext, aad)
    except QuarantineUnavailable:
        raise
    except Exception as exc:
        raise QuarantineUnavailable("Quarantine evidence could not be authenticated") from exc
