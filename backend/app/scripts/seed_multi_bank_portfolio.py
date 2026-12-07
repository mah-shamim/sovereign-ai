"""Explicit opt-in, idempotent seeder for the ten-bank synthetic portfolio.

This creates tenant-scoped demo rows only. It never creates real identities or bank credentials.
Run with ENABLE_MULTI_BANK_DEMO_SEED=true in a non-production environment after migrations.
"""
import json
import os
from pathlib import Path

from sqlalchemy import text

from app.core.config import settings
from app.core.db import db_session

MARKER = "SYNTHETIC_DEMO_ONLY"
ROOT = Path(__file__).resolve().parents[3]
FIXTURE = ROOT / "config" / "demo_customer_portfolio.json"
BANK_FIXTURE = ROOT / "config" / "demo_banks.json"


def load_and_validate_fixtures():
    portfolio = json.loads(FIXTURE.read_text(encoding="utf-8"))
    banks = json.loads(BANK_FIXTURE.read_text(encoding="utf-8"))
    expected_banks = {row["bank_id"]: row for row in banks["banks"]}
    if portfolio.get("environment") != "demo" or portfolio.get("data_classification") != MARKER:
        raise ValueError("Portfolio fixture must be explicitly classified as synthetic demo data")
    if set(portfolio.get("banks", [])) != set(expected_banks) or len(expected_banks) != 10:
        raise ValueError("Portfolio and bank manifest must contain the same ten bank IDs")
    customers = portfolio.get("customers", [])
    if len(customers) != 100 or len({row["customer_id"] for row in customers}) != 100:
        raise ValueError("Expected 100 unique synthetic global customer correlation IDs")
    membership_counts = []
    membership_keys = set()
    for customer in customers:
        if customer.get("synthetic_marker") != MARKER:
            raise ValueError("Every customer must carry the synthetic-only marker")
        memberships = customer.get("bank_memberships", [])
        if not memberships or len({m["bank_id"] for m in memberships}) != len(memberships):
            raise ValueError("Customer bank memberships must be non-empty and unique")
        membership_counts.append(len(memberships))
        for membership in memberships:
            bank_id = membership["bank_id"]
            if bank_id not in expected_banks or not membership.get("local_customer_ref"):
                raise ValueError("Unknown bank or missing bank-local customer reference")
            key = (bank_id, membership["local_customer_ref"])
            if key in membership_keys:
                raise ValueError("Duplicate bank-local customer reference")
            membership_keys.add(key)
            if not membership.get("accounts") or any(not ref for ref in membership["accounts"]):
                raise ValueError("Every bank membership must have account references")
    if sum(n == 10 for n in membership_counts) != 20:
        raise ValueError("Expected exactly 20 customers in all ten banks")
    if sum(1 < n < 10 for n in membership_counts) != 50:
        raise ValueError("Expected exactly 50 customers in multiple banks")
    if sum(n == 1 for n in membership_counts) != 30:
        raise ValueError("Expected exactly 30 customers in one bank")
    for collection, key, expected in (
        ("loans", "loan_id", 40), ("letters_of_credit", "lc_id", 25)
    ):
        rows = portfolio.get(collection, [])
        if len(rows) != expected or len({row[key] for row in rows}) != expected:
            raise ValueError(f"Expected {expected} unique synthetic {collection}")
        for row in rows:
            if row.get("synthetic_marker") != MARKER or row.get("bank_id") not in expected_banks:
                raise ValueError(f"Invalid synthetic {collection} row")
            if row.get("decision_policy") != "HUMAN_REVIEW_REQUIRED" and collection == "loans":
                raise ValueError("Loan decisions must remain under human review")
            if row.get("issuance_enabled") is not False and collection == "letters_of_credit":
                raise ValueError("LC issuance must remain disabled")
            if not any(
                customer["customer_id"] == row["customer_id"]
                and any(m["bank_id"] == row["bank_id"] and
                        m["local_customer_ref"] == row["bank_local_customer_ref"]
                        for m in customer["bank_memberships"])
                for customer in customers
            ):
                raise ValueError(f"{collection} row is not linked to a customer membership in its bank")
    return portfolio, banks


def seed_multi_bank_demo_portfolio():
    if settings.environment == "production":
        raise RuntimeError("Multi-bank demo portfolio seed is disabled in production")
    if os.getenv("ENABLE_MULTI_BANK_DEMO_SEED", "").strip().lower() != "true":
        raise RuntimeError("Set ENABLE_MULTI_BANK_DEMO_SEED=true to explicitly enable synthetic multi-bank seeding")
    portfolio, bank_manifest = load_and_validate_fixtures()
    bank_by_id = {row["bank_id"]: row for row in bank_manifest["banks"]}
    tenants = {}
    # Tenant registry rows are created only for the explicit synthetic demo manifest.
    with db_session() as db:
        for bank_id, bank in bank_by_id.items():
            tenant_id = bank["tenant_id"]
            existing = db.execute(
                text("SELECT name FROM tenants WHERE id=:id"), {"id": tenant_id}
            ).scalar_one_or_none()
            if existing is None:
                db.execute(text("INSERT INTO tenants(id,name) VALUES (:id,:name)"),
                           {"id": tenant_id, "name": bank["display_name"]})
            elif existing != bank["display_name"]:
                raise RuntimeError(f"Refusing to reuse tenant ID {tenant_id} for a different institution")
            tenants[bank_id] = tenant_id

    counts = {bank_id: {"customers": 0, "accounts": 0, "loans": 0, "letters_of_credit": 0}
              for bank_id in bank_by_id}
    customer_lookup = {}
    for customer in portfolio["customers"]:
        for membership in customer["bank_memberships"]:
            customer_lookup[(membership["bank_id"], customer["customer_id"])] = membership
    loans_by_bank = {bank_id: [] for bank_id in bank_by_id}
    lcs_by_bank = {bank_id: [] for bank_id in bank_by_id}
    for row in portfolio["loans"]:
        loans_by_bank[row["bank_id"]].append(row)
    for row in portfolio["letters_of_credit"]:
        lcs_by_bank[row["bank_id"]].append(row)

    for bank_id, tenant_id in tenants.items():
        bank = bank_by_id[bank_id]
        with db_session(tenant_id) as db:
            for customer in portfolio["customers"]:
                membership = next((m for m in customer["bank_memberships"] if m["bank_id"] == bank_id), None)
                if membership is None:
                    continue
                customer_id = f"{bank_id}-{customer['customer_id']}"
                metadata = json.dumps({"data_classification": MARKER,
                                       "customer_type": customer["customer_type"],
                                       "source_fixture": "demo_customer_portfolio.json"})
                inserted = db.execute(text("""
                    INSERT INTO demo_portfolio_customers
                      (id,tenant_id,global_customer_id,local_customer_ref,customer_type,metadata)
                    VALUES (:id,:tenant,:global_id,:local_ref,:kind,CAST(:metadata AS jsonb))
                    ON CONFLICT (tenant_id,local_customer_ref) DO NOTHING RETURNING id
                """), {"id": customer_id, "tenant": tenant_id, "global_id": customer["customer_id"],
                       "local_ref": membership["local_customer_ref"], "kind": customer["customer_type"],
                       "metadata": metadata}).scalar_one_or_none()
                counts[bank_id]["customers"] += int(inserted is not None)
                for account_ref in membership["accounts"]:
                    account_id = f"{bank_id}-{account_ref}"
                    result = db.execute(text("""
                        INSERT INTO demo_portfolio_accounts
                          (id,tenant_id,customer_id,local_account_ref,currency,metadata)
                        VALUES (:id,:tenant,:customer,:account,'BDT',CAST(:metadata AS jsonb))
                        ON CONFLICT (tenant_id,local_account_ref) DO NOTHING RETURNING id
                    """), {"id": account_id, "tenant": tenant_id, "customer": customer_id,
                           "account": account_ref,
                           "metadata": json.dumps({"data_classification": MARKER})}).scalar_one_or_none()
                    counts[bank_id]["accounts"] += int(result is not None)

            for row in loans_by_bank[bank_id]:
                local_ref = row["bank_local_customer_ref"]
                customer_id = f"{bank_id}-{row['customer_id']}"
                result = db.execute(text("""
                    INSERT INTO demo_portfolio_loans
                      (id,tenant_id,loan_ref,customer_id,amount_bdt,product,status,decision_policy,metadata)
                    VALUES (:id,:tenant,:ref,:customer,:amount,:product,:status,:policy,CAST(:metadata AS jsonb))
                    ON CONFLICT (tenant_id,loan_ref) DO NOTHING RETURNING id
                """), {"id": f"{bank_id}-{row['loan_id']}", "tenant": tenant_id,
                       "ref": row["loan_id"], "customer": customer_id,
                       "amount": row["amount_bdt"], "product": row["product"],
                       "status": row["status"], "policy": row["decision_policy"],
                       "metadata": json.dumps({"data_classification": MARKER,
                                               "bank_local_customer_ref": local_ref})}).scalar_one_or_none()
                counts[bank_id]["loans"] += int(result is not None)

            for row in lcs_by_bank[bank_id]:
                result = db.execute(text("""
                    INSERT INTO demo_portfolio_letters_of_credit
                      (id,tenant_id,lc_ref,customer_id,amount_bdt,status,issuance_enabled,metadata)
                    VALUES (:id,:tenant,:ref,:customer,:amount,:status,false,CAST(:metadata AS jsonb))
                    ON CONFLICT (tenant_id,lc_ref) DO NOTHING RETURNING id
                """), {"id": f"{bank_id}-{row['lc_id']}", "tenant": tenant_id,
                       "ref": row["lc_id"], "customer": f"{bank_id}-{row['customer_id']}",
                       "amount": row["amount_bdt"], "status": row["status"],
                       "metadata": json.dumps({"data_classification": MARKER,
                                               "bank_local_customer_ref": row["bank_local_customer_ref"],
                                               "issuance_enabled": False})}).scalar_one_or_none()
                counts[bank_id]["letters_of_credit"] += int(result is not None)

    return {"synthetic_only": True, "banks": counts,
            "totals": {key: sum(row[key] for row in counts.values()) for key in
                       ("customers", "accounts", "loans", "letters_of_credit")}}


if __name__ == "__main__":
    print(json.dumps(seed_multi_bank_demo_portfolio(), indent=2))
