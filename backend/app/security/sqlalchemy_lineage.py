"""PostgreSQL-backed tenant-isolated, hash-chained data lineage."""
from __future__ import annotations

import hashlib
import json
from sqlalchemy import text

from app.core.db import db_session
from .data_controls import LineageEvent


class SQLAlchemyLineageChain:
    """Append-only application API; external WORM replication is still required."""

    def __init__(self, session_context=db_session):
        self._session_context = session_context

    def append(self, *, tenant_id: str, dataset_id: str, action: str,
               source_ref: str, actor_id: str) -> LineageEvent:
        if not all((tenant_id, dataset_id, action, source_ref, actor_id)):
            raise ValueError("tenant, dataset, action, source and actor are required")
        body_fields = {
            "tenant_id": tenant_id, "dataset_id": dataset_id, "action": action,
            "source_ref": source_ref, "actor_id": actor_id,
        }
        with self._session_context(tenant_id) as session:
            # One lock per tenant keeps the global tenant chain linear under concurrent writers.
            session.execute(text(
                "SELECT pg_advisory_xact_lock(hashtextextended(:tenant_id, 1))"
            ), {"tenant_id": tenant_id})
            previous = session.execute(text("""
                SELECT event_hash FROM data_lineage_events
                WHERE tenant_id=:tenant_id ORDER BY id DESC LIMIT 1
            """), {"tenant_id": tenant_id}).scalar_one_or_none() or ("0" * 64)
            canonical = {**body_fields, "previous_hash": previous}
            digest = hashlib.sha256(json.dumps(
                canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")).hexdigest()
            session.execute(text("""
                INSERT INTO data_lineage_events
                  (tenant_id,dataset_id,action,source_ref,actor_id,previous_hash,event_hash)
                VALUES (:tenant_id,:dataset_id,:action,:source_ref,:actor_id,:previous_hash,:event_hash)
            """), {**body_fields, "previous_hash": previous, "event_hash": digest})
        return LineageEvent(tenant_id, dataset_id, action, source_ref, actor_id, previous, digest)

    def verify(self, tenant_id: str) -> bool:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        previous = "0" * 64
        with self._session_context(tenant_id) as session:
            rows = session.execute(text("""
                SELECT tenant_id,dataset_id,action,source_ref,actor_id,previous_hash,event_hash
                FROM data_lineage_events WHERE tenant_id=:tenant_id ORDER BY id
            """), {"tenant_id": tenant_id}).mappings().all()
        for row in rows:
            body = {
                "tenant_id": row["tenant_id"], "dataset_id": row["dataset_id"],
                "action": row["action"], "source_ref": row["source_ref"],
                "actor_id": row["actor_id"], "previous_hash": previous,
            }
            digest = hashlib.sha256(json.dumps(
                body, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            ).encode("utf-8")).hexdigest()
            if row["previous_hash"] != previous or row["event_hash"] != digest:
                return False
            previous = row["event_hash"]
        return True

    def events(self, tenant_id: str, dataset_id: str | None = None) -> tuple[LineageEvent, ...]:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        with self._session_context(tenant_id) as session:
            rows = session.execute(text("""
                SELECT tenant_id,dataset_id,action,source_ref,actor_id,previous_hash,event_hash
                FROM data_lineage_events
                WHERE tenant_id=:tenant_id AND (CAST(:dataset_id AS VARCHAR) IS NULL OR dataset_id=:dataset_id)
                ORDER BY id
            """), {"tenant_id": tenant_id, "dataset_id": dataset_id}).mappings().all()
        return tuple(LineageEvent(
            row["tenant_id"], row["dataset_id"], row["action"], row["source_ref"],
            row["actor_id"], row["previous_hash"], row["event_hash"]
        ) for row in rows)
