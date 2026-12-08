"""PostgreSQL-backed, tenant-scoped replay protection for demo Banker APIs."""
from __future__ import annotations

import hashlib
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.db import db_session

NONCE_TTL_SECONDS = 60
MAX_CACHED_NONCES = 10000


class NonceStoreFull(Exception):
    """The bounded nonce store is full; callers must fail closed."""


def consume_nonce(tenant_id: str, nonce: str, now: int) -> bool:
    """Atomically consume a nonce across all API replicas.

    The tenant advisory lock serializes expiry cleanup/capacity checks. The unique
    tenant+digest key is the final replay race guard. Database errors deliberately
    propagate so the HTTP middleware can fail closed with 503.
    """
    digest = hashlib.sha256(nonce.encode("ascii")).hexdigest()
    with db_session(tenant_id) as db:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:tenant))"),
                   {"tenant": tenant_id})
        db.execute(text("""
          DELETE FROM banker_api_nonces
          WHERE tenant_id=:tenant AND expires_at <= to_timestamp(:now)
        """), {"tenant": tenant_id, "now": now})
        count = db.execute(text("""
          SELECT count(*) FROM banker_api_nonces WHERE tenant_id=:tenant
        """), {"tenant": tenant_id}).scalar_one()
        if count >= MAX_CACHED_NONCES:
            raise NonceStoreFull()
        inserted = db.execute(text("""
          INSERT INTO banker_api_nonces(tenant_id,nonce_sha256,expires_at)
          VALUES (:tenant,:digest,to_timestamp(:now + :ttl))
          ON CONFLICT (tenant_id,nonce_sha256) DO NOTHING
          RETURNING nonce_sha256
        """), {"tenant": tenant_id, "digest": digest, "now": now,
               "ttl": NONCE_TTL_SECONDS}).first()
        return inserted is not None
