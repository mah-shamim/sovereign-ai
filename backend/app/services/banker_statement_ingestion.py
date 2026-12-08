"""Durable, review-only ingestion of synthetic bank statement snapshots."""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from sqlalchemy import text
from app.core.db import db_session

CLASSIFICATION = "SYNTHETIC_DEMO_ONLY"
BANK_PATTERN = re.compile(r"^bank-(?:0[1-9]|10)$")
MAX_TRANSACTIONS = 500


def _money(value: Any, field: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"{field} must be a valid decimal") from None
    if not amount.is_finite() or amount < 0 or amount > Decimal("1000000000000") or amount.as_tuple().exponent < -2:
        raise ValueError(f"{field} is outside the permitted range or precision")
    return amount


def validate_statement(bank_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    if not BANK_PATTERN.fullmatch(bank_id):
        raise ValueError("unknown demo bank")
    if payload.get("bank_id") != bank_id or payload.get("data_classification") != CLASSIFICATION:
        raise ValueError("bank identity or synthetic classification mismatch")
    statement_id = str(payload.get("statement_id", ""))
    account_ref = str(payload.get("account_ref", ""))
    if not re.fullmatch(re.escape(bank_id) + r"-SYN-STMT-[0-9]{5}", statement_id):
        raise ValueError("invalid bank-local statement reference")
    if not re.fullmatch(re.escape(bank_id.upper()) + r"-SYN-ACC-[0-9]{4}", account_ref):
        raise ValueError("invalid bank-local account reference")
    try:
        statement_date = date.fromisoformat(str(payload.get("statement_date", "")))
    except ValueError:
        raise ValueError("statement_date must be an ISO date") from None
    currency = str(payload.get("currency", "")).upper()
    if currency != "BDT":
        raise ValueError("only synthetic BDT statements are accepted")
    opening = _money(payload.get("opening_balance"), "opening_balance")
    closing = _money(payload.get("closing_balance"), "closing_balance")
    transactions = payload.get("transactions")
    if not isinstance(transactions, list) or len(transactions) > MAX_TRANSACTIONS:
        raise ValueError("transactions must be a list containing at most 500 rows")
    clean_rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in transactions:
        if not isinstance(row, Mapping):
            raise ValueError("statement transaction must be an object")
        txid = str(row.get("transaction_id", ""))
        if not re.fullmatch(re.escape(bank_id) + r"-SYN-TXN-[0-9]{5}", txid):
            raise ValueError("invalid bank-local statement transaction reference")
        if txid in seen:
            raise ValueError("duplicate transaction_id within statement")
        seen.add(txid)
        amount = _money(row.get("amount"), "transaction amount")
        tx_currency = str(row.get("currency", "")).upper()
        status = str(row.get("status", "")).upper()
        reference = str(row.get("reference", "")).strip()
        if tx_currency != currency or not status or len(status) > 32 or len(reference) > 120:
            raise ValueError("invalid statement transaction currency, status, or reference")
        clean_rows.append({"transaction_id": txid, "amount": format(amount, "f"),
                           "currency": tx_currency, "status": status, "reference": reference})
    canonical = {
        "bank_id": bank_id, "statement_id": statement_id, "account_ref": account_ref,
        "statement_date": statement_date.isoformat(), "currency": currency,
        "opening_balance": format(opening, "f"), "closing_balance": format(closing, "f"),
        "transactions": clean_rows, "data_classification": CLASSIFICATION,
    }
    digest = hashlib.sha256(json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    return {**canonical, "source_payload_sha256": digest}


def ingest_synthetic_statement(bank_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
    statement = validate_statement(bank_id, payload)
    with db_session(bank_id) as db:
        inserted = db.execute(text("""
          INSERT INTO banker_ingested_statements
            (id,tenant_id,bank_id,source_statement_id,account_ref,statement_date,currency,
             opening_balance,closing_balance,transaction_count,source_payload_sha256,
             status,payload,metadata)
          VALUES (:id,:tenant,:bank,:statement,:account,:statement_date,:currency,
             :opening,:closing,:count,:digest,'RECEIVED_REVIEW_REQUIRED',
             CAST(:payload AS jsonb),CAST(:metadata AS jsonb))
          ON CONFLICT (tenant_id,source_statement_id) DO NOTHING
          RETURNING id
        """), {
            "id": f"{bank_id}:{statement['statement_id']}", "tenant": bank_id, "bank": bank_id,
            "statement": statement["statement_id"], "account": statement["account_ref"],
            "statement_date": statement["statement_date"], "currency": statement["currency"],
            "opening": statement["opening_balance"], "closing": statement["closing_balance"],
            "count": len(statement["transactions"]), "digest": statement["source_payload_sha256"],
            "payload": json.dumps(statement), "metadata": json.dumps({"data_classification": CLASSIFICATION,
                "source": "read_only_demo_banker_api"}),
        }).scalar_one_or_none()
        if inserted is None:
            existing = db.execute(text("""
              SELECT source_payload_sha256 FROM banker_ingested_statements
              WHERE tenant_id=:tenant AND source_statement_id=:statement
            """), {"tenant": bank_id, "statement": statement["statement_id"]}).scalar_one_or_none()
            if existing != statement["source_payload_sha256"]:
                raise ValueError("source statement ID was reused with a different payload")
            return {"status": "duplicate", "inserted": False, "statement_id": statement["statement_id"]}
    return {"status": "RECEIVED_REVIEW_REQUIRED", "inserted": True,
            "statement_id": statement["statement_id"], "transaction_count": len(statement["transactions"])}
