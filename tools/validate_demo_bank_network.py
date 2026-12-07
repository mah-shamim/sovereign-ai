#!/usr/bin/env python3
"""Validate the synthetic 10-bank demo topology without network access."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "config" / "demo_banks.json"

def validate(data):
    errors = []
    banks = data.get("banks", [])
    if data.get("institution_count") != 10 or len(banks) != 10:
        errors.append("exactly 10 additional demo banks are required")
    shared = [b for b in banks if b.get("integration_mode") == "shared_sovereign_api"]
    external = [b for b in banks if b.get("integration_mode") == "external_banker_api"]
    if len(shared) != 5 or data.get("shared_sovereign_api_count") != 5:
        errors.append("exactly five shared Sovereign API banks are required")
    if len(external) != 5 or data.get("external_banker_api_count") != 5:
        errors.append("exactly five external Banker API banks are required")
    ids = [b.get("bank_id") for b in banks]
    tenants = [b.get("tenant_id") for b in banks]
    if len(set(ids)) != 10 or len(set(tenants)) != 10 or None in tenants:
        errors.append("bank IDs and tenant IDs must be unique and non-empty")
    for bank in banks:
        if bank.get("data_classification") != "SYNTHETIC_DEMO_ONLY":
            errors.append(f"{bank.get('bank_id')}: synthetic data marker missing")
        if bank.get("writes_enabled") is not False:
            errors.append(f"{bank.get('bank_id')}: financial writes must remain disabled")
        if bank.get("external_credentials_required") is not False:
            errors.append(f"{bank.get('bank_id')}: manifest must not contain credentials")
        profile = bank.get("seed_profile", {})
        for key, minimum in (("accounts", 100), ("transactions", 200)):
            if profile.get(key, 0) < minimum:
                errors.append(f"{bank.get('bank_id')}: {key} must be >= {minimum}")
        if bank.get("integration_mode") == "shared_sovereign_api":
            if bank.get("api_base") != data.get("common_sovereign_api_base"):
                errors.append(f"{bank.get('bank_id')}: shared API base mismatch")
        elif bank.get("integration_mode") == "external_banker_api":
            if not str(bank.get("api_base", "")).startswith("http://banker-"):
                errors.append(f"{bank.get('bank_id')}: external API must use internal mock service")
        else:
            errors.append(f"{bank.get('bank_id')}: unknown integration mode")
    forbidden = {"password", "secret", "token", "api_key", "private_key", "client_secret"}
    def walk(value, path="$"):
        if isinstance(value, dict):
            for key, child in value.items():
                if key.lower() in forbidden:
                    errors.append(f"credential-like field forbidden at {path}.{key}")
                walk(child, f"{path}.{key}")
        elif isinstance(value, list):
            for i, child in enumerate(value):
                walk(child, f"{path}[{i}]")
    walk(data)
    return errors

def main():
    try:
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"FAIL: cannot load manifest: {exc}", file=sys.stderr)
        return 2
    errors = validate(data)
    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print("PASS: 10 synthetic demo banks; 5 shared Sovereign API; 5 isolated mock Banker APIs")
    print("PASS: unique tenant IDs; >=100 accounts and >=200 transactions per bank")
    print("PASS: no credentials; financial writes disabled")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
