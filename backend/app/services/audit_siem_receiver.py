"""Independent SIEM receiver verification and durable idempotency ledger.

This is a reference receiver-side control, not a network server or WORM store.
"""
import hashlib
import json
import sqlite3
from pathlib import Path

from app.core.audit_export_signature import canonical_export_bytes, verify_export_signature


class DeliveryRejected(ValueError):
    """A signed audit delivery failed receiver validation."""


class IdempotencyConflict(DeliveryRejected):
    """An idempotency key was reused with a different signed payload."""


def verify_delivery(payload: dict, trusted_public_keys: dict, idempotency_key: str) -> dict:
    if not isinstance(payload, dict) or payload.get("format") != "sovereign-ai-audit-event-v1":
        raise DeliveryRejected("unsupported_payload_format")
    tenant = payload.get("tenant_id")
    event = payload.get("event")
    signature = payload.get("signature")
    if not isinstance(tenant, str) or not tenant or not isinstance(event, dict):
        raise DeliveryRejected("invalid_tenant_or_event")
    if str(event.get("tenant_id")) != tenant or event.get("id") is None:
        raise DeliveryRejected("event_tenant_or_id_mismatch")
    delivery_id = payload.get("delivery_id")
    if not isinstance(delivery_id, str) or not delivery_id:
        raise DeliveryRejected("missing_delivery_id")
    expected_key = f"sovereign-audit-{tenant}-{event['id']}"
    if not isinstance(idempotency_key, str) or idempotency_key != expected_key:
        raise DeliveryRejected("idempotency_key_mismatch")
    if not isinstance(signature, dict):
        raise DeliveryRejected("missing_signature")
    key_id = signature.get("key_id")
    public_key = trusted_public_keys.get(key_id) if isinstance(key_id, str) else None
    if not public_key:
        raise DeliveryRejected("untrusted_signing_key")
    result = verify_export_signature(payload, public_key)
    if not result.get("valid"):
        raise DeliveryRejected("signature_" + str(result.get("status", "invalid")))
    digest = hashlib.sha256(canonical_export_bytes(payload)).hexdigest()
    return {
        "tenant_id": tenant,
        "event_id": str(event["id"]),
        "delivery_id": delivery_id,
        "idempotency_key": expected_key,
        "payload_sha256": digest,
        "key_id": key_id,
    }


class DeliveryLedger:
    """SQLite-backed durable deduplication ledger; protect the DB file and backups."""

    def __init__(self, database_path: str):
        self.database_path = str(database_path)
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS accepted_deliveries (
                    idempotency_key TEXT PRIMARY KEY,
                    payload_sha256 TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    delivery_id TEXT NOT NULL,
                    accepted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def _connect(self):
        db = sqlite3.connect(self.database_path, timeout=10)
        db.execute("PRAGMA busy_timeout=10000")
        return db

    def accept(self, verified: dict) -> dict:
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT payload_sha256,delivery_id FROM accepted_deliveries WHERE idempotency_key=?",
                (verified["idempotency_key"],),
            ).fetchone()
            if existing:
                if existing[0] != verified["payload_sha256"]:
                    raise IdempotencyConflict("idempotency_key_payload_conflict")
                return {"status": "duplicate", "delivery_id": existing[1]}
            db.execute("""
                INSERT INTO accepted_deliveries
                (idempotency_key,payload_sha256,tenant_id,event_id,delivery_id)
                VALUES (?,?,?,?,?)
            """, (
                verified["idempotency_key"], verified["payload_sha256"],
                verified["tenant_id"], verified["event_id"], verified["delivery_id"],
            ))
            return {"status": "accepted", "delivery_id": verified["delivery_id"]}


def load_trusted_keys(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as stream:
        value = json.load(stream)
    if not isinstance(value, dict) or not value or any(
        not isinstance(k, str) or not isinstance(v, str) or not v for k, v in value.items()
    ):
        raise ValueError("trusted key file must be a non-empty JSON object of key_id to base64 public key")
    return value
