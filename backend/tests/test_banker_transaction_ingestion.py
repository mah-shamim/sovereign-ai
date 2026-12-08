import pytest

from app.services.banker_transaction_ingestion import validate_transaction_batch


def sample(bank="bank-06"):
    return {"bank_id": bank, "data_classification": "SYNTHETIC_DEMO_ONLY",
            "items": [{"event_id": f"{bank}-SYN-TXN-00001",
                       "account_ref": f"{bank.upper()}-SYN-ACC-0001",
                       "amount": "1250.50", "currency": "BDT", "direction": "credit"}]}


def test_validates_synthetic_bank_local_transaction():
    rows = validate_transaction_batch("bank-06", sample())
    assert rows[0]["amount"] == "1250.50"
    assert len(rows[0]["source_payload_sha256"]) == 64


@pytest.mark.parametrize("mutate", [
    lambda p: p.update(data_classification="REAL_BANK_DATA"),
    lambda p: p.update(bank_id="bank-07"),
    lambda p: p["items"][0].update(event_id="bank-07-SYN-TXN-00001"),
    lambda p: p["items"][0].update(account_ref="BANK-07-SYN-ACC-0001"),
    lambda p: p["items"][0].update(amount="-1"),
    lambda p: p["items"][0].update(amount="NaN"),
    lambda p: p["items"][0].update(currency="USD"),
    lambda p: p["items"][0].update(direction="transfer"),
])
def test_rejects_untrusted_or_invalid_rows(mutate):
    payload = sample()
    mutate(payload)
    with pytest.raises(ValueError):
        validate_transaction_batch("bank-06", payload)


def test_rejects_duplicate_ids_and_oversized_batches():
    payload = sample()
    payload["items"].append(dict(payload["items"][0]))
    with pytest.raises(ValueError, match="duplicate"):
        validate_transaction_batch("bank-06", payload)
    payload = sample()
    payload["items"] *= 101
    with pytest.raises(ValueError, match="at most"):
        validate_transaction_batch("bank-06", payload)


def test_rejects_amount_precision_that_would_be_rounded_by_postgres():
    payload = sample()
    payload["items"][0]["amount"] = "10.001"
    with pytest.raises(ValueError, match="two decimals"):
        validate_transaction_batch("bank-06", payload)
