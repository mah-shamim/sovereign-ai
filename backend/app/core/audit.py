import hashlib
import json
from datetime import datetime, timezone
from sqlalchemy import text
from .db import db_session

def audit_event(action: str, actor: str, tenant: str, details: dict | None = None, db=None, request_id: str | None = None):
    """Append a hash-chained audit record. Pass the caller's DB session for atomic writes."""
    payload = json.dumps(details or {}, sort_keys=True, separators=(",", ":"), default=str)
    def append(session):
        session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:tenant))"), {"tenant": str(tenant)})
        previous = session.execute(
            text("SELECT event_hash FROM audit_events WHERE tenant_id=:tenant ORDER BY id DESC LIMIT 1"),
            {"tenant": str(tenant)},
        ).scalar()
        occurred = datetime.now(timezone.utc).isoformat()
        material = "|".join([str(previous or ""), str(tenant), str(actor), action, occurred, payload, str(request_id or "")])
        digest = hashlib.sha256(material.encode()).hexdigest()
        session.execute(text("""
            INSERT INTO audit_events(tenant_id, actor, action, details, previous_hash, event_hash, request_id, created_at)
            VALUES (:tenant, :actor, :action, CAST(:details AS jsonb), :previous, :digest, :request_id, :created)
        """), {
            "tenant": str(tenant), "actor": str(actor), "action": action, "details": payload,
            "previous": previous, "digest": digest, "request_id": request_id, "created": occurred,
        })
    if db is not None:
        append(db)
    else:
        with db_session(str(tenant)) as session:
            append(session)
