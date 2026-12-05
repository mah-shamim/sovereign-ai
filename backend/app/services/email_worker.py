"""At-least-once SMTP delivery from the tenant-scoped PostgreSQL outbox."""
import logging
import os
import time
from datetime import datetime, timezone

from sqlalchemy import text

from app.core.audit import audit_event
from app.core.db import db_session
from app.services.email_outbox import decrypt_email_payload
from app.services.mailer import send_password_reset_email

log = logging.getLogger("sovereign.email_worker")


def claim_email():
    # Tenant IDs are enumerated without exposing tenant-owned message contents.
    with db_session() as db:
        tenants = db.execute(text("SELECT id FROM tenants ORDER BY id")).scalars().all()
    for tenant_id in tenants:
        tenant = str(tenant_id)
        with db_session(tenant) as db:
            exhausted = db.execute(text("""
              UPDATE email_outbox
              SET status='failed',locked_at=NULL,failed_at=now(),
                  last_error='AttemptsExhausted',payload_ciphertext=:empty
              WHERE status='processing'
                AND locked_at < now() - interval '2 minutes'
                AND attempts >= max_attempts
              RETURNING id,user_id
            """), {"empty": b""}).mappings().all()
            for item in exhausted:
                audit_event("auth.password_reset.email_failed", str(item["user_id"]), tenant,
                            {"delivery": "failed", "message_id": str(item["id"]),
                             "error_type": "AttemptsExhausted"}, db=db)
            row = db.execute(text("""
              WITH candidate AS (
                SELECT id FROM email_outbox
                WHERE (status='queued' OR (status='processing' AND locked_at < now() - interval '2 minutes'))
                  AND available_at <= now() AND attempts < max_attempts
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED LIMIT 1
              )
              UPDATE email_outbox e
              SET status='processing',locked_at=now(),attempts=attempts+1
              FROM candidate c
              WHERE e.id=c.id
              RETURNING e.id,e.tenant_id,e.user_id,e.reset_token_id,e.payload_ciphertext,e.expires_at,e.attempts,e.max_attempts
            """)).mappings().first()
            if row:
                return dict(row)
    return None


def is_reset_token_active(tenant_id: str, token_id: str) -> bool:
    with db_session(tenant_id) as db:
        return db.execute(text("""
          SELECT 1 FROM password_reset_tokens
          WHERE id=:id AND tenant_id=:tenant AND used_at IS NULL AND expires_at > now()
        """), {"id": token_id, "tenant": tenant_id}).first() is not None


def process_email(job: dict) -> bool:
    tenant = str(job["tenant_id"])
    message_id = str(job["id"])
    expires_at = job["expires_at"]
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if not is_reset_token_active(tenant, str(job["reset_token_id"])):
        with db_session(tenant) as db:
            db.execute(text("""
              UPDATE email_outbox
              SET status='failed',locked_at=NULL,failed_at=now(),
                  last_error='ResetTokenInactive',payload_ciphertext=:empty
              WHERE id=:id AND tenant_id=:tenant AND status='processing'
            """), {"empty": b"", "id": message_id, "tenant": tenant})
            audit_event("auth.password_reset.email_cancelled", str(job["user_id"]), tenant,
                        {"delivery": "cancelled", "message_id": message_id}, db=db)
        return False
    if expires_at <= datetime.now(timezone.utc):
        with db_session(tenant) as db:
            db.execute(text("""
              UPDATE email_outbox
              SET status='failed',locked_at=NULL,failed_at=now(),
                  last_error='ResetLinkExpired',payload_ciphertext=:empty
              WHERE id=:id AND tenant_id=:tenant AND status='processing'
            """), {"empty": b"", "id": message_id, "tenant": tenant})
            audit_event("auth.password_reset.email_expired", str(job["user_id"]), tenant,
                        {"delivery": "expired", "message_id": message_id}, db=db)
        return False
    try:
        payload = decrypt_email_payload(message_id, tenant, bytes(job["payload_ciphertext"]))
        send_password_reset_email(payload["recipient"], payload["reset_url"])
        with db_session(tenant) as db:
            db.execute(text("""
              UPDATE email_outbox
              SET status='sent',sent_at=now(),locked_at=NULL,last_error=NULL,payload_ciphertext=:empty
              WHERE id=:id AND tenant_id=:tenant AND status='processing'
            """), {"empty": b"", "id": message_id, "tenant": tenant})
            audit_event("auth.password_reset.email_sent", str(job["user_id"]), tenant,
                        {"delivery": "sent", "message_id": message_id}, db=db)
        return True
    except Exception as exc:
        retry = int(job["attempts"]) < int(job["max_attempts"])
        delay = min(3600, 5 * (2 ** max(0, int(job["attempts"]) - 1)))
        with db_session(tenant) as db:
            db.execute(text("""
              UPDATE email_outbox
              SET status=:status,locked_at=NULL,last_error=:error,
                  available_at=now() + (:delay * interval '1 second'),
                  failed_at=CASE WHEN :retry THEN NULL ELSE now() END,
                  payload_ciphertext=CASE WHEN :retry THEN payload_ciphertext ELSE :empty END
              WHERE id=:id AND tenant_id=:tenant AND status='processing'
            """), {"status": "queued" if retry else "failed",
                   "error": type(exc).__name__[:120], "delay": delay,
                   "retry": retry, "empty": b"", "id": message_id, "tenant": tenant})
            if not retry:
                audit_event("auth.password_reset.email_failed", str(job["user_id"]), tenant,
                            {"delivery": "failed", "message_id": message_id,
                             "error_type": type(exc).__name__[:120]}, db=db)
        # Never log ciphertext, email addresses, reset URLs, or exception text.
        log.warning("Email outbox delivery attempt failed: message_id=%s retry=%s error_type=%s",
                    message_id, retry, type(exc).__name__)
        return False


def main():
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    poll = max(1.0, float(os.getenv("EMAIL_OUTBOX_POLL_SECONDS", "2")))
    while True:
        try:
            job = claim_email()
            if job:
                process_email(job)
            else:
                time.sleep(poll)
        except Exception as exc:
            # Keep the service alive during database restarts/migrations.
            log.warning("Email outbox poll failed: error_type=%s", type(exc).__name__)
            time.sleep(poll)


if __name__ == "__main__":
    main()
