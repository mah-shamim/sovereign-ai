import base64
import hashlib
from pathlib import Path
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.scripts.migrate_quarantine_to_s3 import _decrypt_and_verify, _source_file
from app.scripts.quarantine_backup import _verify
from app.core.quarantine import QuarantineUnavailable


def encrypted_payload(raw: bytes, tenant: str, evidence_id: str, key: bytes) -> bytes:
    nonce = b"n" * 12
    aad = f"sovereign-quarantine:v1:{tenant}:{evidence_id}".encode()
    return b"SQA1" + nonce + AESGCM(key).encrypt(nonce, raw, aad)


def test_migration_verifies_encrypted_payload_and_plaintext_hash():
    raw = b"bank statement evidence"
    key = b"k" * 32
    encoded = base64.b64encode(key).decode()
    evidence_id = str(uuid4())
    payload = encrypted_payload(raw, "tenant-a", evidence_id, key)
    digest = hashlib.sha256(raw).hexdigest()

    _decrypt_and_verify(payload, "tenant-a", evidence_id, digest, encoded)
    with pytest.raises(QuarantineUnavailable):
        _decrypt_and_verify(payload, "tenant-b", evidence_id, digest, encoded)
    with pytest.raises(QuarantineUnavailable):
        _decrypt_and_verify(payload, "tenant-a", evidence_id, "0" * 64, encoded)


def test_backup_verification_checks_decryption_and_metadata_hash():
    raw = b"encrypted evidence backup"
    key = b"b" * 32
    encoded = base64.b64encode(key).decode()
    evidence_id = str(uuid4())
    payload = encrypted_payload(raw, "tenant-b", evidence_id, key)
    digest = hashlib.sha256(raw).hexdigest()

    encrypted_digest = _verify(payload, "tenant-b", evidence_id, digest, encoded)
    assert encrypted_digest == hashlib.sha256(payload).hexdigest()
    with pytest.raises(QuarantineUnavailable):
        _verify(payload, "tenant-b", evidence_id, "f" * 64, encoded)


def test_migration_source_path_rejects_symlink_and_wrong_storage_key(tmp_path):
    evidence_id = str(uuid4())
    real_file = tmp_path / f"{evidence_id}.sqa"
    real_file.write_bytes(b"ciphertext")
    assert _source_file(tmp_path, evidence_id, real_file.name) == real_file

    with pytest.raises(ValueError):
        _source_file(tmp_path, evidence_id, "../outside.sqa")

    outside = tmp_path.parent / "outside-evidence.sqa"
    outside.write_bytes(b"outside")
    link = tmp_path / f"{uuid4()}.sqa"
    link.symlink_to(outside)
    with pytest.raises(ValueError):
        _source_file(tmp_path, link.stem, link.name)

def test_backup_rejects_cross_tenant_authenticated_payload():
    raw = b"tenant-bound evidence"
    key = b"c" *  32
    encoded = base64.b64encode(key).decode()
    evidence_id = str(uuid4())
    payload = encrypted_payload(raw, "tenant-a", evidence_id, key)
    digest = hashlib.sha256(raw).hexdigest()

    with pytest.raises(QuarantineUnavailable, match="authentication failed"):
        _verify(payload, "tenant-b", evidence_id, digest, encoded)
