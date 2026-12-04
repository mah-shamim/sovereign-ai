"""Scheduled, tenant-scoped two-phase retention purge for encrypted quarantine evidence."""
import logging
import os
import time
from pathlib import Path
from uuid import UUID

from sqlalchemy import text

from app.core.audit import audit_event
from app.core.config import settings
from app.core.db import db_session
from app.core.object_storage import get_quarantine_store, ObjectStorageUnavailable

log = logging.getLogger("sovereign.quarantine_retention")
POLL_SECONDS = max(300, int(os.getenv("QUARANTINE_RETENTION_POLL_SECONDS", "3600")))
BATCH_SIZE = 100


def _evidence_path(storage_key: str, evidence_id: str, storage_dir: str) -> Path:
    """Compatibility validator for legacy filesystem evidence keys."""
    canonical_id = str(UUID(evidence_id))
    if storage_key != canonical_id + ".sqa":
        raise ValueError("Unexpected quarantine storage key")
    root = Path(storage_dir).resolve()
    path = root / storage_key
    if path.parent != root or path.is_symlink():
        raise ValueError("Unsafe quarantine storage path")
    return path


def purge_expired_once(storage_dir: str | None = None, store=None) -> dict:
    """Mark eligible evidence pending, then delete bytes and metadata.

    The pending state allows a later pass to resume after interruption between
    object deletion and database commit. Legal holds are always excluded.
    Storage availability is checked before any metadata is marked for purge.
    """
    store = store or get_quarantine_store(storage_dir or settings.quarantine_storage_dir)
    try:
        store.ensure_ready()
    except ObjectStorageUnavailable as exc:
        # Keep the actionable filesystem diagnostic for existing fail-closed tests/runbooks.
        raise RuntimeError(
            f"Quarantine object storage is unavailable ({exc}); refusing retention deletion"
        ) from exc

    with db_session() as db:
        tenant_ids = [row[0] for row in db.execute(text("SELECT id FROM tenants ORDER BY id")).all()]

    marked = deleted = missing = 0
    for tenant_id in tenant_ids:
        with db_session(tenant_id) as db:
            rows = db.execute(text("""
              SELECT id,sha256,storage_key FROM document_quarantine_evidence
              WHERE tenant_id=:tenant AND purge_state='active'
                AND legal_hold=FALSE AND expires_at <= now()
              ORDER BY expires_at,id LIMIT :limit FOR UPDATE SKIP LOCKED
            """), {"tenant": tenant_id, "limit": BATCH_SIZE}).mappings().all()
            for row in rows:
                db.execute(text("""UPDATE document_quarantine_evidence
                  SET purge_state='pending' WHERE id=:id AND tenant_id=:tenant"""),
                  {"id": row["id"], "tenant": tenant_id})
                audit_event("documents.quarantine.purge_started", "system:retention",
                            tenant_id, {"evidence_id": row["id"], "sha256": row["sha256"]}, db=db)
                marked += 1

        while True:
            with db_session(tenant_id) as db:
                row = db.execute(text("""
                  SELECT id,sha256,storage_key FROM document_quarantine_evidence
                  WHERE tenant_id=:tenant AND purge_state='pending' AND legal_hold=FALSE
                  ORDER BY expires_at,id LIMIT 1 FOR UPDATE SKIP LOCKED
                """), {"tenant": tenant_id}).mappings().first()
                if not row:
                    break
                try:
                    storage_exists = store.exists(tenant_id, row["storage_key"])
                    if storage_exists:
                        store.delete(tenant_id, row["storage_key"])
                except ObjectStorageUnavailable:
                    raise
                if not storage_exists:
                    missing += 1
                audit_event("documents.quarantine.purged", "system:retention", tenant_id,
                            {"evidence_id": row["id"], "sha256": row["sha256"],
                             "storage_missing": not storage_exists}, db=db)
                db.execute(text("""DELETE FROM document_quarantine_evidence
                  WHERE id=:id AND tenant_id=:tenant AND purge_state='pending' AND legal_hold=FALSE"""),
                  {"id": row["id"], "tenant": tenant_id})
                deleted += 1
    return {"marked": marked, "deleted": deleted, "missing_files": missing}


def run_forever() -> None:
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    while True:
        try:
            result = purge_expired_once()
            if result["marked"] or result["deleted"] or result["missing_files"]:
                log.info("Quarantine retention pass: %s", result)
        except Exception:
            log.exception("Quarantine retention pass failed; pending evidence will be retried")
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    run_forever()
