"""Operator-run encrypted quarantine backup and isolated restore verification.

This utility copies encrypted objects only. It does not change database metadata,
legal holds, retention dates, or the active storage backend.
"""
import argparse
import hashlib
import os

from sqlalchemy import text
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

from app.core.config import settings
from app.core.db import db_session
from app.core.object_storage import get_quarantine_store, ObjectStorageUnavailable
from app.core.quarantine import _key, QuarantineUnavailable


def _verify(payload: bytes, tenant_id: str, evidence_id: str,
            expected_sha256: str, key_b64: str) -> str:
    if len(payload) < 32 or payload[:4] != b"SQA1":
        raise QuarantineUnavailable("Invalid encrypted quarantine envelope")
    nonce, ciphertext = payload[4:16], payload[16:]
    aad = f"sovereign-quarantine:v1:{tenant_id}:{evidence_id}".encode()
    try:
        plaintext = AESGCM(_key(key_b64)).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise QuarantineUnavailable("Backup evidence authentication failed") from exc
    digest = hashlib.sha256(plaintext).hexdigest()
    if digest != expected_sha256:
        raise QuarantineUnavailable("Backup plaintext checksum does not match metadata")
    return hashlib.sha256(payload).hexdigest()


def _evidence_rows():
    with db_session() as db:
        tenants = [row[0] for row in db.execute(text("SELECT id FROM tenants ORDER BY id")).all()]
    for tenant_id in tenants:
        with db_session(tenant_id) as db:
            rows = db.execute(text("""
              SELECT id,sha256,storage_key FROM document_quarantine_evidence
              WHERE tenant_id=:tenant AND purge_state='active'
                AND (legal_hold=TRUE OR expires_at > now())
              ORDER BY created_at,id
            """), {"tenant": tenant_id}).mappings().all()
        for row in rows:
            yield tenant_id, row


def run(mode: str, apply: bool = False) -> dict:
    store = get_quarantine_store()
    if store.__class__.__name__ != "S3QuarantineStore":
        raise RuntimeError("Backup/restore exercise requires QUARANTINE_STORAGE_BACKEND=s3")
    store.ensure_ready()
    client = store._get_client()
    backup_bucket = os.getenv("QUARANTINE_S3_BACKUP_BUCKET", "").strip()
    restore_bucket = os.getenv("QUARANTINE_S3_RESTORE_TEST_BUCKET", "").strip()
    if mode == "backup" and not backup_bucket:
        raise RuntimeError("QUARANTINE_S3_BACKUP_BUCKET is required")
    if mode == "restore-test" and (not backup_bucket or not restore_bucket):
        raise RuntimeError("Backup and isolated restore-test bucket names are required")
    if backup_bucket == store.bucket or restore_bucket in {store.bucket, backup_bucket}:
        raise RuntimeError("Backup and restore-test buckets must be distinct from each other and primary")

    scanned = copied = verified = 0
    for tenant_id, row in _evidence_rows():
        evidence_id = str(row["id"])
        storage_key = row["storage_key"]
        object_key = store._key(tenant_id, storage_key)
        source_bucket = store.bucket if mode == "backup" else backup_bucket
        destination_bucket = backup_bucket if mode == "backup" else restore_bucket
        try:
            payload = client.get_object(Bucket=source_bucket, Key=object_key)["Body"].read()
        except Exception as exc:
            raise RuntimeError(f"Missing or unreadable {mode} source object for evidence {evidence_id}") from exc
        encrypted_digest = _verify(payload, tenant_id, evidence_id,
                                   row["sha256"], settings.quarantine_encryption_key)
        scanned += 1

        if apply:
            client.copy_object(
                Bucket=destination_bucket,
                Key=object_key,
                CopySource={"Bucket": source_bucket, "Key": object_key},
                MetadataDirective="COPY",
                ServerSideEncryption="AES256",
            )
            restored = client.get_object(Bucket=destination_bucket, Key=object_key)["Body"].read()
            restored_digest = _verify(restored, tenant_id, evidence_id,
                                      row["sha256"], settings.quarantine_encryption_key)
            if restored_digest != encrypted_digest:
                raise RuntimeError(f"Encrypted checksum mismatch after {mode} for evidence {evidence_id}")
            verified += 1

    return {
        "operation": mode,
        "mode": "apply" if apply else "dry-run",
        "scanned": scanned,
        "copied_and_verified": verified,
        "database_changed": False,
        "active_bucket_changed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--backup", action="store_true", help="Copy primary encrypted objects to backup bucket")
    action.add_argument("--restore-test", action="store_true",
                        help="Copy backup objects into an isolated restore-test bucket and verify")
    parser.add_argument("--apply", action="store_true",
                        help="Perform copies; without this flag only validate source objects")
    args = parser.parse_args()
    mode = "backup" if args.backup else "restore-test"
    print(run(mode, apply=args.apply))


if __name__ == "__main__":
    main()
