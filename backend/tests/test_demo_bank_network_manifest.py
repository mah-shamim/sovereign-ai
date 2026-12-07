import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from validate_demo_bank_network import validate


def load_manifest():
    return json.loads((ROOT / "config" / "demo_banks.json").read_text(encoding="utf-8"))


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
    assert any("credential-like field" in error for error in validate(data))


def test_rejects_incomplete_seed_profile():
    data = load_manifest()
    data["banks"][0]["seed_profile"]["accounts"] = 99
    assert any("accounts must be >= 100" in error for error in validate(data))
