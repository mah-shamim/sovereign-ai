"""Non-destructive, idempotent migration of encrypted quarantine evidence to S3.

Run from backend with the API database credentials and QUARANTINE_STORAGE_BACKEND=s3.
The source filesystem volume is read-only from this tool's perspective and is never
deleted. First run without --apply; only cut over after every row verifies.
"""
import argparse
import hashlib
import logging
from pathlib import Path
from uuid import UUID

from sqlalchemy import text
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

from app.core.config import settings
from app.core.db import db_session
from app.core.object_storage import get_quarantine_store, ObjectStorageUnavailable
from app.core.quarantine import _key, QuarantineUnavailable


def _source_file(root: Path, evidence_id: str, storage_key: str) -> Path:
    canonical = str(UUID(evidence_id))
    if storage_key != canonical + ".sqa":
        raise ValueError(f"Unexpected storage key for evidence {canonical}")
    resolved_root = root.resolve(strict=True)
    candidate = root / storage_key
    if candidate.is_symlink() or candidate.resolve(strict=True).parent != resolved_root:
        raise ValueError(f"Unsafe source path for evidence {canonical}")
    if not candidate.is_file():
        raise FileNotFoundError(f"Source evidence file is missing: {canonical}")
    return candidate


def _decrypt_and_verify(payload: bytes, tenant_id: str, evidence_id: str,
                        expected_sha256: str, key_b64: str) -> None:
    if len(payload) < 32 or payload[:4] != b"SQA1":
        raise QuarantineUnavailable("Invalid encrypted quarantine envelope")
    nonce, ciphertext = payload[4:16], payload[16:]
    aad = f"sovereign-quarantine:v1:{tenant_id}:{evidence_id}".encode()
    try:
        plaintext = AESGCM(_key(key_b64)).decrypt(nonce, ciphertext, aad)
    except InvalidTag as exc:
        raise QuarantineUnavailable("Quarantine evidence authentication failed") from exc
    if hashlib.sha256(plaintext).hexdigest() != expected_sha256:
        raise QuarantineUnavailable("Plaintext SHA-256 does not match quarantine metadata")


def migrate(source_dir: str, apply: bool = False, limit: int = 0) -> dict:
    root = Path(source_dir)
    if not root.exists() or not root.is_dir() or root.is_symlink():
        raise RuntimeError("Source quarantine directory is missing or unsafe")
    store = get_quarantine_store()
    if store.__class__.__name__ != "S3QuarantineStore":
        raise RuntimeError("Set QUARANTINE_STORAGE_BACKEND=s3 before running migration")
    store.ensure_ready()

    with db_session() as db:
        tenant_ids = [row[0] for row in db.execute(text("SELECT id FROM tenants ORDER BY id")).all()]

    scanned = copied = already_present = 0
    for tenant_id in tenant_ids:
        with db_session(tenant_id) as db:
            query = """
              SELECT id,sha256,storage_key FROM document_quarantine_evidence
              WHERE tenant_id=:tenant AND purge_state='active'
                AND (legal_hold=TRUE OR expires_at > now())
              ORDER BY created_at,id
            """
            if limit > 0:
                query += " LIMIT :limit"
            rows = db.execute(text(query), {"tenant": tenant_id, "limit": limit} if limit > 0
                              else {"tenant": tenant_id}).mappings().all()

        for row in rows:
            evidence_id = str(UUID(row["id"]))
            source = _source_file(root, evidence_id, row["storage_key"])
            encrypted = source.read_bytes()
            _decrypt_and_verify(encrypted, tenant_id, evidence_id,
                                row["sha256"], settings.quarantine_encryption_key)
            encrypted_digest = hashlib.sha256(encrypted).hexdigest()
            scanned += 1

            if store.exists(tenant_id, row["storage_key"]):
                existing = store.get(tenant_id, row["storage_key"])
                if hashlib.sha256(existing).hexdigest() != encrypted_digest:
                    raise RuntimeError(f"Destination mismatch for evidence {evidence_id}; refusing overwrite")
                _decrypt_and_verify(existing, tenant_id, evidence_id,
                                    row["sha256"], settings.quarantine_encryption_key)
                already_present += 1
                continue

            if not apply:
                continue

            store.put(tenant_id, row["storage_key"], encrypted)
            restored = store.get(tenant_id, row["storage_key"])
            if hashlib.sha256(restored).hexdigest() != encrypted_digest:
                raise RuntimeError(f"Encrypted object checksum mismatch for evidence {evidence_id}")
            _decrypt_and_verify(restored, tenant_id, evidence_id,
                                row["sha256"], settings.quarantine_encryption_key)
            copied += 1

    return {
        "mode": "apply" if apply else "dry-run",
        "scanned": scanned,
        "copied": copied,
        "already_present_verified": already_present,
        "source_deleted": False,
        "metadata_changed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", default=settings.quarantine_storage_dir)
    parser.add_argument("--apply", action="store_true",
                        help="Copy and verify objects. Without this flag the command is read-only.")
    parser.add_argument("--limit", type=int, default=0,
                        help="Optional small batch limit for a controlled pilot.")
    args = parser.parse_args()
    if args.limit < 0:
        parser.error("--limit must be zero (all) or a positive integer")
    logging.basicConfig(level="INFO")
    print(migrate(args.source_dir, apply=args.apply, limit=args.limit))


if __name__ == "__main__":
    main()
