"""Durable PostgreSQL store for tenant-scoped model release governance."""
from __future__ import annotations

import hashlib
import json

from sqlalchemy import text

from app.core.db import db_session
from .model_registry import ModelRelease, ReleaseState


class SQLAlchemyRegistryStore:
    """PostgreSQL-backed registry; release state and audit commit atomically."""

    def __init__(self, session_context=db_session):
        self._session_context = session_context

    @staticmethod
    def _save_in_session(session, release: ModelRelease) -> None:
        release.validate()
        session.execute(text("""
            INSERT INTO model_releases
              (tenant_id, model_name, version, artifact_sha256, prompt_sha256, benchmark_id,
               benchmark_passed, author_user_id, approver_user_id, state)
            VALUES
              (:tenant_id, :model_name, :version, :artifact_sha256, :prompt_sha256, :benchmark_id,
               :benchmark_passed, :author_user_id, :approver_user_id, :state)
            ON CONFLICT (tenant_id, model_name, version) DO UPDATE SET
              artifact_sha256=EXCLUDED.artifact_sha256,
              prompt_sha256=EXCLUDED.prompt_sha256,
              benchmark_id=EXCLUDED.benchmark_id,
              benchmark_passed=EXCLUDED.benchmark_passed,
              approver_user_id=EXCLUDED.approver_user_id,
              state=EXCLUDED.state,
              updated_at=now()
        """), {
            "tenant_id": release.tenant_id, "model_name": release.model_name, "version": release.version,
            "artifact_sha256": release.artifact_sha256, "prompt_sha256": release.prompt_sha256,
            "benchmark_id": release.benchmark_id, "benchmark_passed": release.benchmark_passed,
            "author_user_id": release.author_user_id, "approver_user_id": release.approver_user_id,
            "state": release.state.value,
        })

    @staticmethod
    def _set_active_in_session(session, tenant_id: str, model_name: str, version: str | None) -> None:
        if version is None:
            session.execute(text("""
                DELETE FROM active_model_releases
                WHERE tenant_id=:tenant_id AND model_name=:model_name
            """), {"tenant_id": tenant_id, "model_name": model_name})
            return
        session.execute(text("""
            UPDATE model_releases SET state='approved', updated_at=now()
            WHERE tenant_id=:tenant_id AND model_name=:model_name
              AND state='active' AND version<>:version
        """), {"tenant_id": tenant_id, "model_name": model_name, "version": version})
        session.execute(text("""
            INSERT INTO active_model_releases (tenant_id, model_name, version)
            VALUES (:tenant_id, :model_name, :version)
            ON CONFLICT (tenant_id, model_name) DO UPDATE SET
              version=EXCLUDED.version, updated_at=now()
        """), {"tenant_id": tenant_id, "model_name": model_name, "version": version})

    @staticmethod
    def _append_audit_in_session(session, tenant_id: str, event: dict) -> None:
        # Serialize writers per tenant to prevent forks when two events append concurrently.
        session.execute(text(
            "SELECT pg_advisory_xact_lock(hashtextextended(:tenant_id, 0))"
        ), {"tenant_id": tenant_id})
        previous = session.execute(text("""
            SELECT event_hash FROM model_governance_audit
            WHERE tenant_id=:tenant_id ORDER BY id DESC LIMIT 1
        """), {"tenant_id": tenant_id}).scalar_one_or_none() or ("0" * 64)
        canonical = json.dumps(
            {"event": event, "previous_hash": previous},
            sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        session.execute(text("""
            INSERT INTO model_governance_audit
              (tenant_id, event, previous_hash, event_hash)
            VALUES (:tenant_id, CAST(:event AS jsonb), :previous_hash, :event_hash)
        """), {
            "tenant_id": tenant_id,
            "event": json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
            "previous_hash": previous,
            "event_hash": digest,
        })

    def save_and_audit(self, release: ModelRelease, event: dict, active_version=...) -> None:
        release.validate()
        if event.get("tenant_id") != release.tenant_id:
            raise ValueError("audit event tenant must match model release tenant")
        with self._session_context(release.tenant_id) as session:
            self._save_in_session(session, release)
            if active_version is not ...:
                self._set_active_in_session(session, release.tenant_id, release.model_name, active_version)
            self._append_audit_in_session(session, release.tenant_id, event)

    def get(self, tenant_id: str, model_name: str, version: str) -> ModelRelease | None:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        with self._session_context(tenant_id) as session:
            row = session.execute(text("""
                SELECT tenant_id, model_name, version, artifact_sha256, prompt_sha256,
                       benchmark_id, benchmark_passed, author_user_id, approver_user_id, state
                FROM model_releases
                WHERE tenant_id=:tenant_id AND model_name=:model_name AND version=:version
            """), {"tenant_id": tenant_id, "model_name": model_name, "version": version}).mappings().first()
        if not row:
            return None
        return ModelRelease(
            tenant_id=row["tenant_id"], model_name=row["model_name"], version=row["version"],
            artifact_sha256=row["artifact_sha256"], prompt_sha256=row["prompt_sha256"],
            benchmark_id=row["benchmark_id"], benchmark_passed=row["benchmark_passed"],
            author_user_id=row["author_user_id"], approver_user_id=row["approver_user_id"],
            state=ReleaseState(row["state"]),
        )

    def save(self, release: ModelRelease) -> None:
        release.validate()
        with self._session_context(release.tenant_id) as session:
            self._save_in_session(session, release)

    def set_active(self, tenant_id: str, model_name: str, version: str | None) -> None:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        with self._session_context(tenant_id) as session:
            self._set_active_in_session(session, tenant_id, model_name, version)

    def get_active(self, tenant_id: str, model_name: str) -> str | None:
        if not tenant_id:
            raise ValueError("tenant_id is required")
        with self._session_context(tenant_id) as session:
            return session.execute(text("""
                SELECT version FROM active_model_releases
                WHERE tenant_id=:tenant_id AND model_name=:model_name
            """), {"tenant_id": tenant_id, "model_name": model_name}).scalar_one_or_none()

    def append_audit(self, event: dict) -> None:
        tenant_id = event.get("tenant_id")
        if not tenant_id:
            raise ValueError("tenant-scoped audit event is required")
        with self._session_context(tenant_id) as session:
            self._append_audit_in_session(session, tenant_id, event)
