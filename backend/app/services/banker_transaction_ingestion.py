"""Idempotent, tenant-scoped ingestion of synthetic Banker API transactions.

This module stores source events for reconciliation only. It never posts to the
operational ledger, initiates payments, or changes account balances.
"""
from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence

from sqlalchemy import text
from app.core.db import db_session

CLASSIFICATION = "SYNTHETIC_DEMO_ONLY"
BANK_PATTERN = re.compile(r"^bank-(?:0[1-9]|10)$")
MAX_BATCH = 100


def validate_transaction_batch(bank_id: str, payload: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Validate an untrusted read-only adapter response before persistence."""
    if not BANK_PATTERN.fullmatch(bank_id):
        raise ValueError("unknown demo bank")
    if payload.get("bank_id") != bank_id or payload.get("data_classification") != CLASSIFICATION:
        raise ValueError("bank identity or synthetic classification mismatch")
    rows = payload.get("items")
    if not isinstance(rows, list) or len(rows) > MAX_BATCH:
        raise ValueError("items must be a list containing at most 100 rows")
    validated: list[dict[str, Any]] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("transaction row must be an object")
        event_id = str(row.get("event_id", ""))
        account_ref = str(row.get("account_ref", ""))
        if not re.fullmatch(re.escape(bank_id) + r"-SYN-TXN-[0-9]{5}", event_id):
            raise ValueError("invalid bank-local event reference")
        if not re.fullmatch(re.escape(bank_id.upper()) + r"-SYN-ACC-[0-9]{4}", account_ref):
            raise ValueError("invalid bank-local account reference")
        if event_id in seen:
            raise ValueError("duplicate event_id within batch")
        seen.add(event_id)
        try:
            amount = Decimal(str(row.get("amount", "")))
        except (InvalidOperation, ValueError):
            raise ValueError("amount must be a valid decimal") from None
        if (not amount.is_finite() or amount <= 0 or amount > Decimal("1000000000")
                or amount.as_tuple().exponent < -2):
            raise ValueError("amount is outside the permitted range or has more than two decimals")
        currency = str(row.get("currency", "")).upper()
        direction = str(row.get("direction", "")).lower()
        if currency != "BDT" or direction not in {"credit", "debit"}:
            raise ValueError("unsupported currency or transaction direction")
        canonical = {"event_id": event_id, "account_ref": account_ref,
                     "amount": format(amount, "f"), "currency": currency,
                     "direction": direction}
        digest = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        validated.append({**canonical, "source_payload_sha256": digest})
    return validated


def ingest_synthetic_transactions(bank_id: str, payload: Mapping[str, Any]) -> dict[str, int]:
    """Persist validated source events idempotently under the bank tenant RLS."""
    rows = validate_transaction_batch(bank_id, payload)
    inserted = 0
    duplicates = 0
    with db_session(bank_id) as db:
        for row in rows:
            result = db.execute(text("""
              INSERT INTO banker_ingested_transactions
                (id, tenant_id, bank_id, source_event_id, account_ref, amount,
                 currency, direction, source_payload_sha256, status, metadata)
              VALUES
                (:id, :tenant_id, :bank_id, :event_id, :account_ref, :amount,
                 :currency, :direction, :digest, 'RECEIVED_REVIEW_REQUIRED',
                 CAST(:metadata AS jsonb))
              ON CONFLICT (tenant_id, source_event_id) DO NOTHING
              RETURNING id
            """), {
                "id": f"{bank_id}:{row['event_id']}", "tenant_id": bank_id,
                "bank_id": bank_id, "event_id": row["event_id"],
                "account_ref": row["account_ref"], "amount": row["amount"],
                "currency": row["currency"], "direction": row["direction"],
                "digest": row["source_payload_sha256"],
                "metadata": json.dumps({"data_classification": CLASSIFICATION,
                                        "source": "read_only_demo_banker_api"})
            }).first()
            if result is None:
                existing_digest = db.execute(text("""
                  SELECT source_payload_sha256 FROM banker_ingested_transactions
                  WHERE tenant_id=:tenant_id AND source_event_id=:event_id
                """), {"tenant_id": bank_id, "event_id": row["event_id"]}).scalar_one_or_none()
                if existing_digest != row["source_payload_sha256"]:
                    raise ValueError("source event ID was reused with a different payload")
                duplicates += 1
            else:
                inserted += 1
    return {"received": len(rows), "inserted": inserted, "duplicates": duplicates}
