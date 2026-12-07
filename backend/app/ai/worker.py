"""PostgreSQL-backed asynchronous document embedding worker."""
import asyncio
import hashlib
import logging
import os
from uuid import uuid4
from sqlalchemy import text
from app.ai.rag import chunk_text
from app.ai.providers import provider
from app.core.db import db_session
from app.security.data_controls import redact_unstructured_text

log = logging.getLogger("sovereign.document_worker")


def prepare_index_chunks(source: str) -> list[str]:
    """Redact supported secrets/identifiers before any text reaches embeddings.

    The source document remains unchanged for evidence fidelity and authorized
    document review. Only derived chunk text and embeddings use this transform.
    """
    return chunk_text(redact_unstructured_text(source))


def claim_job():
    # Enumerate tenant IDs, then claim under each tenant's RLS context.
    with db_session() as db:
        tenant_ids = db.execute(text("SELECT id FROM tenants ORDER BY id")).scalars().all()
    for tenant in tenant_ids:
        with db_session(str(tenant)) as db:
            row = db.execute(text("""
              WITH candidate AS (
                SELECT id FROM document_ingestion_jobs
                WHERE (status='queued' OR (status='running' AND locked_at < now() - interval '5 minutes'))
                  AND available_at <= now() AND attempts < max_attempts
                ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
              )
              UPDATE document_ingestion_jobs j
              SET status='running',locked_at=now(),attempts=attempts+1
              FROM candidate c WHERE j.id=c.id
              RETURNING j.id,j.tenant_id,j.document_id,j.payload,j.attempts,j.max_attempts
            """)).mappings().first()
            if row:
                return dict(row)
    return None


async def process_job(job: dict):
    tenant = str(job["tenant_id"])
    try:
        # Queue rows contain identifiers only; source text stays in the document table.
        with db_session(tenant) as db:
            source = db.execute(text("""
              SELECT content FROM ai_documents
              WHERE id=:doc AND tenant_id=:tenant
            """), {"doc": job["document_id"], "tenant": tenant}).scalar_one_or_none()
        if source is None:
            raise ValueError("Source document is missing or outside tenant scope")
        # Redaction occurs before embedding and before derived chunk persistence.
        chunks = prepare_index_chunks(source)
        vectors = [await provider.embed(chunk) for chunk in chunks]
        with db_session(tenant) as db:
            db.execute(text("DELETE FROM ai_document_chunks WHERE tenant_id=:t AND document_id=:d"),
                       {"t": tenant, "d": job["document_id"]})
            for index, (chunk, vector) in enumerate(zip(chunks, vectors)):
                db.execute(text("""
                  INSERT INTO ai_document_chunks
                    (id,tenant_id,document_id,chunk_index,content,content_hash,embedding)
                  VALUES (:id,:tenant,:doc,:idx,:content,:hash,CAST(:embedding AS vector))
                """), {"id": str(uuid4()), "tenant": tenant, "doc": job["document_id"],
                       "idx": index, "content": chunk, "hash": hashlib.sha256(chunk.encode()).hexdigest(),
                       "embedding": "[" + ",".join(str(float(v)) for v in vector) + "]"})
            db.execute(text("""
              UPDATE ai_documents SET processing_status='indexed',processing_error=NULL,updated_at=now()
              WHERE id=:doc AND tenant_id=:tenant
            """), {"doc": job["document_id"], "tenant": tenant})
            db.execute(text("""
              UPDATE document_ingestion_jobs SET status='succeeded',finished_at=now(),locked_at=NULL
              WHERE id=:id AND tenant_id=:tenant
            """), {"id": job["id"], "tenant": tenant})
    except Exception as exc:
        with db_session(tenant) as db:
            retry = int(job["attempts"]) < int(job["max_attempts"])
            db.execute(text("""
              UPDATE document_ingestion_jobs SET status=:status,last_error=:error,locked_at=NULL,
                available_at=now() + (:delay * interval '1 second'),
                finished_at=CASE WHEN :retry THEN NULL ELSE now() END
              WHERE id=:id AND tenant_id=:tenant
            """), {"status": "queued" if retry else "failed", "error": str(exc)[:1000],
                   "delay": min(300, 2 ** int(job["attempts"])), "retry": retry,
                   "id": job["id"], "tenant": tenant})
            db.execute(text("""
              UPDATE ai_documents SET processing_status=:status,processing_error=:error,updated_at=now()
              WHERE id=:doc AND tenant_id=:tenant
            """), {"status": "queued" if retry else "failed", "error": str(exc)[:1000],
                   "doc": job["document_id"], "tenant": tenant})
        log.exception("Document ingestion job %s failed", job["id"])


async def main():
    while True:
        job = claim_job()
        if job:
            await process_job(job)
        else:
            await asyncio.sleep(float(os.getenv("WORKER_POLL_SECONDS", "2")))


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    asyncio.run(main())
