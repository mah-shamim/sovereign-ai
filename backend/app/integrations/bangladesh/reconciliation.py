"""Read-only deterministic reconciliation primitives."""
from __future__ import annotations
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Iterable, Mapping, Any

@dataclass(frozen=True)
class Transaction:
    transaction_id: str
    amount: Decimal
    currency: str
    status: str
    reference: str = ""

    @classmethod
    def from_mapping(cls, row: Mapping[str, Any]) -> "Transaction":
        transaction_id = str(row.get("transaction_id", "")).strip()
        currency = str(row.get("currency", "")).strip().upper()
        status = str(row.get("status", "")).strip().upper()
        if not transaction_id:
            raise ValueError("transaction_id is required")
        if not currency or len(currency) != 3 or not currency.isalpha():
            raise ValueError("currency must be a 3-letter code")
        if not status:
            raise ValueError("status is required")
        try:
            amount = Decimal(str(row.get("amount", "")))
        except (InvalidOperation, ValueError):
            raise ValueError("amount must be a valid decimal") from None
        if not amount.is_finite() or amount < 0:
            raise ValueError("amount must be finite and non-negative")
        return cls(transaction_id, amount, currency, status, str(row.get("reference", "")).strip())

@dataclass
class ReconciliationResult:
    matched: list[str] = field(default_factory=list)
    missing_in_statement: list[str] = field(default_factory=list)
    missing_in_ledger: list[str] = field(default_factory=list)
    amount_mismatches: list[dict[str, str]] = field(default_factory=list)
    currency_mismatches: list[dict[str, str]] = field(default_factory=list)
    status_mismatches: list[dict[str, str]] = field(default_factory=list)
    reference_mismatches: list[dict[str, str]] = field(default_factory=list)
    duplicate_ledger_ids: list[str] = field(default_factory=list)
    duplicate_statement_ids: list[str] = field(default_factory=list)

    @property
    def clean(self) -> bool:
        return not any((self.missing_in_statement, self.missing_in_ledger, self.amount_mismatches,
            self.currency_mismatches, self.status_mismatches, self.reference_mismatches,
            self.duplicate_ledger_ids, self.duplicate_statement_ids))

    @property
    def requires_review(self) -> bool:
        return not self.clean

def _index(rows: Iterable[Transaction], duplicates: list[str]) -> dict[str, Transaction]:
    grouped: dict[str, list[Transaction]] = defaultdict(list)
    for row in rows:
        grouped[row.transaction_id].append(row)
    for key, values in grouped.items():
        if len(values) > 1:
            duplicates.append(key)
    return {key: values[0] for key, values in grouped.items() if len(values) == 1}

def reconcile_transactions(ledger_rows: Iterable[Mapping[str, Any] | Transaction],
                           statement_rows: Iterable[Mapping[str, Any] | Transaction]) -> ReconciliationResult:
    """Compare immutable snapshots by ID; do not mutate records or post ledger entries."""
    ledger = [r if isinstance(r, Transaction) else Transaction.from_mapping(r) for r in ledger_rows]
    statement = [r if isinstance(r, Transaction) else Transaction.from_mapping(r) for r in statement_rows]
    result = ReconciliationResult()
    left = _index(ledger, result.duplicate_ledger_ids)
    right = _index(statement, result.duplicate_statement_ids)
    result.missing_in_statement.extend(sorted(set(left)-set(right)))
    result.missing_in_ledger.extend(sorted(set(right)-set(left)))
    for txid in sorted(set(left)&set(right)):
        a, b = left[txid], right[txid]
        if a.currency != b.currency:
            result.currency_mismatches.append({"transaction_id": txid, "ledger": a.currency, "statement": b.currency})
        if a.amount != b.amount:
            result.amount_mismatches.append({"transaction_id": txid, "ledger": str(a.amount), "statement": str(b.amount)})
        if a.status != b.status:
            result.status_mismatches.append({"transaction_id": txid, "ledger": a.status, "statement": b.status})
        if a.reference and b.reference and a.reference != b.reference:
            result.reference_mismatches.append({"transaction_id": txid, "ledger": a.reference, "statement": b.reference})
        if (a.currency == b.currency and a.amount == b.amount and a.status == b.status and
            (not a.reference or not b.reference or a.reference == b.reference)):
            result.matched.append(txid)
    return result
