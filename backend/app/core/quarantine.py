"""Encrypted, private filesystem quarantine for malware-positive uploads.

Evidence is encrypted at rest with AES-256-GCM. The API exposes metadata only;
there is intentionally no download or automatic release endpoint.
"""
import base64
import os
import re
import tempfile
from pathlib import Path
from uuid import UUID, uuid4

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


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
    """Persist encrypted evidence atomically; return (evidence_id, sha256)."""
    import hashlib

    if not raw:
        raise QuarantineUnavailable("Refusing to quarantine an empty upload")
    key = _key(key_b64)
    evidence_id = str(uuid4())
    nonce = os.urandom(12)
    aad = f"sovereign-quarantine:v1:{tenant_id}:{evidence_id}".encode()
    encrypted = b"SQA1" + nonce + AESGCM(key).encrypt(nonce, raw, aad)
    root = Path(storage_dir)
    try:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(root, 0o700)
        target = root / f"{evidence_id}.sqa"
        fd, temporary = tempfile.mkstemp(prefix=".pending-", dir=root)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(encrypted)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
            os.chmod(target, 0o600)
        except Exception:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise QuarantineUnavailable("Encrypted quarantine storage is unavailable") from exc
    return evidence_id, hashlib.sha256(raw).hexdigest()


def _read_evidence(evidence_id: str, tenant_id: str, storage_dir: str, key_b64: str) -> bytes:
    """Internal verification helper; deliberately not exposed as an HTTP download."""
    safe_id = _safe_id(evidence_id)
    path = Path(storage_dir) / f"{safe_id}.sqa"
    try:
        payload = path.read_bytes()
        if len(payload) < 4 + 12 + 16 or payload[:4] != b"SQA1":
            raise QuarantineUnavailable("Quarantine evidence envelope is invalid")
        nonce, ciphertext = payload[4:16], payload[16:]
        aad = f"sovereign-quarantine:v1:{tenant_id}:{safe_id}".encode()
        return AESGCM(_key(key_b64)).decrypt(nonce, ciphertext, aad)
    except QuarantineUnavailable:
        raise
    except Exception as exc:
        raise QuarantineUnavailable("Quarantine evidence could not be authenticated") from exc
