import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_demo_bank_network import validate


def load_manifest():
    return json.loads((ROOT / "config" / "demo_banks.json").read_text(encoding="utf-8"))


def load_portfolio():
    return json.loads((ROOT / "config" / "demo_customer_portfolio.json").read_text(encoding="utf-8"))


def bank_ids():
    return {f"bank-{i:02d}" for i in range(1, 11)}


def test_manifest_has_five_shared_and_five_external_banks():
    assert validate(load_manifest()) == []


def test_rejects_duplicate_tenant_ids():
    data = load_manifest()
    data["banks"][1]["tenant_id"] = data["banks"][0]["tenant_id"]
    assert any("unique" in error for error in validate(data))


def test_rejects_enabled_financial_writes():
    data = load_manifest()
    data["banks"][0]["writes_enabled"] = True
    assert any("writes must remain disabled" in error for error in validate(data))


def test_rejects_external_live_url():
    data = load_manifest()
    data["banks"][5]["api_base"] = "https://real-bank.example/api"
    assert any("internal mock service" in error for error in validate(data))


def test_rejects_credential_fields():
    data = load_manifest()
    data["banks"][0]["api_token"] = "not-a-real-secret"
    assert any("credential field forbidden" in error for error in validate(data))


def test_rejects_incomplete_seed_profile():
    data = load_manifest()
    data["banks"][0]["seed_profile"]["accounts"] = 99
    assert any("accounts must be >= 100" in error for error in validate(data))


def test_customer_portfolio_distribution_and_relationships():
    from validate_demo_bank_network import validate_portfolio
    assert validate_portfolio(load_portfolio(), bank_ids()) == []


def test_rejects_loan_for_non_member_bank():
    from validate_demo_bank_network import validate_portfolio
    data = load_portfolio()
    loan = data["loans"][0]
    customer = next(c for c in data["customers"] if c["customer_id"] == loan["customer_id"])
    loan["bank_id"] = next(b for b in bank_ids() if b not in {m["bank_id"] for m in customer["bank_memberships"]})
    assert any("not a customer member" in e for e in validate_portfolio(data, bank_ids()))


def test_rejects_lc_issuance_enabled():
    from validate_demo_bank_network import validate_portfolio
    data = load_portfolio()
    data["letters_of_credit"][0]["issuance_enabled"] = True
    assert any("issuance must be disabled" in e for e in validate_portfolio(data, bank_ids()))


def test_rejects_missing_customer_synthetic_marker():
    from validate_demo_bank_network import validate_portfolio
    data = load_portfolio()
    data["customers"][0]["synthetic_marker"] = "REAL"
    assert any("synthetic marker missing" in e for e in validate_portfolio(data, bank_ids()))
