import copy
import pytest

from app.services.banker_statement_ingestion import validate_statement

BASE = {
    "bank_id": "bank-07",
    "data_classification": "SYNTHETIC_DEMO_ONLY",
    "statement_id": "bank-07-SYN-STMT-90001",
    "account_ref": "BANK-07-SYN-ACC-0001",
    "statement_date": "2026-12-01",
    "currency": "BDT",
    "opening_balance": "10000.00",
    "closing_balance": "11250.50",
    "transactions": [{
        "transaction_id": "bank-07-SYN-TXN-90001",
        "amount": "1250.50",
        "currency": "BDT",
        "status": "SUCCESS",
        "reference": "SYN-REF-90001",
    }],
}


def test_valid_statement_is_canonicalized_and_hashed():
    result = validate_statement("bank-07", BASE)
    assert result["source_payload_sha256"]
    assert len(result["source_payload_sha256"]) == 64
    assert result["transactions"][0]["amount"] == "1250.50"


@pytest.mark.parametrize("field,value", [
    ("data_classification", "CONFIDENTIAL"),
    ("statement_id", "bank-08-SYN-STMT-90001"),
    ("account_ref", "BANK-08-SYN-ACC-0001"),
    ("statement_date", "not-a-date"),
    ("currency", "USD"),
    ("opening_balance", "NaN"),
    ("closing_balance", "-1"),
    ("closing_balance", "1.001"),
])
def test_invalid_statement_fields_are_rejected(field, value):
    payload = copy.deepcopy(BASE)
    payload[field] = value
    with pytest.raises(ValueError):
        validate_statement("bank-07", payload)


def test_statement_rejects_duplicate_or_cross_bank_transaction_refs():
    payload = copy.deepcopy(BASE)
    payload["transactions"].append(copy.deepcopy(payload["transactions"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        validate_statement("bank-07", payload)
    payload = copy.deepcopy(BASE)
    payload["transactions"][0]["transaction_id"] = "bank-08-SYN-TXN-90001"
    with pytest.raises(ValueError, match="bank-local"):
        validate_statement("bank-07", payload)


def test_statement_rejects_oversized_batch_and_bank_identity_mismatch():
    payload = copy.deepcopy(BASE)
    payload["transactions"] = [copy.deepcopy(BASE["transactions"][0]) for _ in range(501)]
    with pytest.raises(ValueError, match="at most 500"):
        validate_statement("bank-07", payload)
    with pytest.raises(ValueError, match="identity"):
        validate_statement("bank-08", BASE)


def test_statement_digest_changes_when_source_snapshot_changes():
    changed = copy.deepcopy(BASE)
    changed["closing_balance"] = "11251.00"
    assert validate_statement("bank-07", BASE)["source_payload_sha256"] != validate_statement("bank-07", changed)["source_payload_sha256"]
