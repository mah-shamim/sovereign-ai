"""At-least-once delivery of signed audit events to an operator-configured HTTPS SIEM gateway."""
import logging
import os
import time

import httpx
from sqlalchemy import text

from app.core.audit_export_signature import sign_audit_export
from app.core.config import settings
from app.core.db import db_session

log = logging.getLogger("sovereign.audit_delivery")


def _endpoint() -> str:
    endpoint = settings.audit_siem_webhook_url.strip()
    if endpoint and not endpoint.startswith("https://"):
        raise RuntimeError("AUDIT_SIEM_WEBHOOK_URL must use HTTPS")
    return endpoint


def claim_delivery():
    with db_session() as db:
        tenants = db.execute(text("SELECT id FROM tenants ORDER BY id")).scalars().all()
    for tenant_id in tenants:
        tenant = str(tenant_id)
        with db_session(tenant) as db:
            row = db.execute(text("""
              WITH candidate AS (
                SELECT id FROM audit_delivery_outbox
                WHERE (status='queued' OR (status='processing' AND locked_at < now() - interval '2 minutes'))
                  AND available_at <= now() AND attempts < max_attempts
                ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
              )
              UPDATE audit_delivery_outbox o
              SET status='processing',locked_at=now(),attempts=attempts+1
              FROM candidate c WHERE o.id=c.id
              RETURNING o.id,o.tenant_id,o.event_id,o.attempts,o.max_attempts
            """)).mappings().first()
            if row:
                event = db.execute(text("""
                  SELECT id,tenant_id,actor,action,details,previous_hash,event_hash,request_id,created_at
                  FROM audit_events WHERE id=:event_id AND tenant_id=:tenant
                """), {"event_id": row["event_id"], "tenant": tenant}).mappings().first()
                if event is None:
                    db.execute(text("""
                      UPDATE audit_delivery_outbox SET status='dead',locked_at=NULL,last_error='AuditEventMissing'
                      WHERE id=:id AND tenant_id=:tenant
                    """), {"id": row["id"], "tenant": tenant})
                    continue
                return {"job": dict(row), "event": dict(event)}
    return None


def deliver(item, client=None):
    endpoint = _endpoint()
    if not endpoint:
        return False
    if not settings.audit_export_signing_private_key or not settings.audit_export_signing_key_id:
        raise RuntimeError("Audit delivery requires configured Ed25519 signing keys")
    job, event = item["job"], item["event"]
    tenant = str(job["tenant_id"])
    created = event["created_at"]
    payload = {
        "format": "sovereign-ai-audit-event-v1",
        "delivery_id": str(job["id"]),
        "tenant_id": tenant,
        "event": {**event, "created_at": created.isoformat() if hasattr(created, "isoformat") else str(created)},
    }
    signed = sign_audit_export(payload, settings.audit_export_signing_private_key, settings.audit_export_signing_key_id)
    http = client or httpx.Client(timeout=httpx.Timeout(10.0), follow_redirects=False)
    owns_client = client is None
    try:
        response = http.post(endpoint, json=signed, headers={
            "Content-Type": "application/json",
            "Idempotency-Key": f"sovereign-audit-{tenant}-{job['event_id']}",
        })
        if not 200 <= response.status_code < 300:
            raise RuntimeError(f"HTTPStatus{response.status_code}")
        with db_session(tenant) as db:
            db.execute(text("""
              UPDATE audit_delivery_outbox SET status='delivered',delivered_at=now(),locked_at=NULL,last_error=NULL
              WHERE id=:id AND tenant_id=:tenant AND status='processing'
            """), {"id": job["id"], "tenant": tenant})
        return True
    except Exception as exc:
        retry = int(job["attempts"]) < int(job["max_attempts"])
        delay = min(3600, 5 * (2 ** max(0, int(job["attempts"]) - 1)))
        with db_session(tenant) as db:
            db.execute(text("""
              UPDATE audit_delivery_outbox
              SET status=:status,locked_at=NULL,last_error=:error,
                  available_at=now() + (:delay * interval '1 second')
              WHERE id=:id AND tenant_id=:tenant AND status='processing'
            """), {"status": "queued" if retry else "dead",
                   "error": type(exc).__name__[:120], "delay": delay,
                   "id": job["id"], "tenant": tenant})
        log.warning("Audit delivery attempt failed: delivery_id=%s retry=%s error_type=%s",
                    job["id"], retry, type(exc).__name__)
        return False
    finally:
        if owns_client:
            http.close()


def main():
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    poll = max(1.0, float(os.getenv("AUDIT_DELIVERY_POLL_SECONDS", "3")))
    while True:
        try:
            if not _endpoint() or not settings.audit_export_signing_private_key or not settings.audit_export_signing_key_id:
                time.sleep(poll)
                continue
            item = claim_delivery()
            if item:
                deliver(item)
            else:
                time.sleep(poll)
        except Exception as exc:
            log.warning("Audit delivery worker poll failed: error_type=%s", type(exc).__name__)
            time.sleep(poll)


if __name__ == "__main__":
    main()
