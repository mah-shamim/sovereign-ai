"""Idempotent synthetic data seed for the Sovereign Demo Bank showcase.

All records are fabricated. This script must never be used to seed production.
"""
import json
import os
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

from app.core.config import settings
from app.core.db import db_session
from app.core.audit import audit_event
from app.core.security import hash_password

MARKER = "SYNTHETIC_DEMO_ONLY"


def seed_demo() -> dict:
    if settings.environment == "production":
        raise RuntimeError("Demo seed is disabled in production")
    tenant_id = settings.bootstrap_tenant_id
    if tenant_id != "sovereign-demo-bank":
        raise RuntimeError("Demo seed requires BOOTSTRAP_TENANT_ID=sovereign-demo-bank")

    counts = {}
    now = datetime.now(timezone.utc)
    with db_session(tenant_id) as db:
        actor = db.execute(
            text("SELECT id FROM users WHERE lower(email)=lower(:email) AND tenant_id=:tenant"),
            {"email": settings.bootstrap_admin_email, "tenant": tenant_id},
        ).scalar_one_or_none()
        if not actor:
            raise RuntimeError("Bootstrap demo administrator is missing")

        demo_users = [
            ("demo-risk-analyst", "risk.analyst@sovereigndemo.local", os.environ["DEMO_RISK_PASSWORD"], "risk_analyst"),
            ("demo-fraud-analyst", "fraud.analyst@sovereigndemo.local", os.environ["DEMO_FRAUD_PASSWORD"], "fraud_analyst"),
            ("demo-compliance-officer", "compliance.officer@sovereigndemo.local", os.environ["DEMO_COMPLIANCE_PASSWORD"], "compliance_officer"),
        ]
        users_created = 0
        for user_id, email, password, role_key in demo_users:
            existing = db.execute(text(
                "SELECT id FROM users WHERE lower(email)=lower(:email) AND tenant_id=:tenant"
            ), {"email": email, "tenant": tenant_id}).scalar_one_or_none()
            if existing:
                continue
            role_id = db.execute(text(
                "SELECT id FROM roles WHERE role_key=:role AND tenant_id IS NULL"
            ), {"role": role_key}).scalar_one()
            db.execute(text("""
                INSERT INTO users(id,email,password_hash,role,tenant_id,active)
                VALUES (:id,:email,:password,:role,:tenant,true)
            """), {"id": user_id, "email": email, "password": hash_password(password),
                   "role": role_key, "tenant": tenant_id})
            db.execute(text("""
                INSERT INTO user_roles(user_id,role_id,tenant_id)
                VALUES (:user,:role,:tenant) ON CONFLICT DO NOTHING
            """), {"user": user_id, "role": role_id, "tenant": tenant_id})
            users_created += 1
        counts["demo_users_created"] = users_created

        accounts = [
            ("demo-account-001", "SDB-CUST-0001-CHK", "checking", "BDT"),
            ("demo-account-002", "SDB-CUST-0002-SAV", "savings", "BDT"),
            ("demo-account-003", "SDB-CUST-0003-BIZ", "business", "BDT"),
        ]
        inserted = 0
        for account_id, ref, kind, currency in accounts:
            result = db.execute(text("""
                INSERT INTO banking_accounts
                  (id,tenant_id,external_ref,account_type,currency,metadata,created_by)
                VALUES (:id,:tenant,:ref,:kind,:currency,CAST(:metadata AS jsonb),:actor)
                ON CONFLICT (tenant_id,external_ref) DO NOTHING RETURNING id
            """), {"id": account_id, "tenant": tenant_id, "ref": ref, "kind": kind,
                   "currency": currency, "metadata": json.dumps({"demo_marker": MARKER}),
                   "actor": actor}).scalar_one_or_none()
            inserted += int(result is not None)
        counts["accounts_created"] = inserted

        transaction_rows = [
            ("demo-tx-001", "SDB-TXN-2026-0001", "demo-account-001", "12500.00", "credit", "salary", 1),
            ("demo-tx-002", "SDB-TXN-2026-0002", "demo-account-001", "2450.00", "debit", "card", 2),
            ("demo-tx-003", "SDB-TXN-2026-0003", "demo-account-002", "50000.00", "credit", "branch", 3),
            ("demo-tx-004", "SDB-TXN-2026-0004", "demo-account-003", "185000.00", "debit", "online", 4),
            ("demo-tx-005", "SDB-TXN-2026-0005", "demo-account-003", "210000.00", "credit", "transfer", 5),
            ("demo-tx-006", "SDB-TXN-2026-0006", "demo-account-001", "980.00", "debit", "mobile", 6),
        ]
        inserted = 0
        for tx_id, ref, account, amount, direction, channel, days_ago in transaction_rows:
            result = db.execute(text("""
                INSERT INTO banking_transactions
                  (id,tenant_id,account_id,external_ref,amount,currency,direction,occurred_at,
                   channel,counterparty_ref,metadata,created_by)
                VALUES (:id,:tenant,:account,:ref,:amount,'BDT',:direction,:occurred,
                        :channel,:counterparty,CAST(:metadata AS jsonb),:actor)
                ON CONFLICT (tenant_id,external_ref) DO NOTHING RETURNING id
            """), {"id": tx_id, "tenant": tenant_id, "account": account, "ref": ref,
                   "amount": amount, "direction": direction, "occurred": now - timedelta(days=days_ago),
                   "channel": channel, "counterparty": f"SDB-COUNTERPARTY-{days_ago:04d}",
                   "metadata": json.dumps({"demo_marker": MARKER}), "actor": actor}).scalar_one_or_none()
            inserted += int(result is not None)
        counts["transactions_created"] = inserted

        cases = [
            ("demo-compliance-001", "aml", "SDB-CUSTOMER-0002", "high",
             "Synthetic high-value activity review for demonstration. No real customer or alert."),
            ("demo-compliance-002", "kyc", "SDB-CUSTOMER-0003", "medium",
             "Synthetic periodic KYC refresh case for demonstration."),
        ]
        inserted = 0
        for case_id, kind, subject, severity, summary in cases:
            result = db.execute(text("""
                INSERT INTO compliance_cases
                  (id,tenant_id,case_type,subject_ref,severity,summary,evidence,created_by)
                VALUES (:id,:tenant,:kind,:subject,:severity,:summary,CAST(:evidence AS jsonb),:actor)
                ON CONFLICT (id) DO NOTHING RETURNING id
            """), {"id": case_id, "tenant": tenant_id, "kind": kind, "subject": subject,
                   "severity": severity, "summary": summary,
                   "evidence": json.dumps([{"type":"demo_note","marker":MARKER}]), "actor": actor}).scalar_one_or_none()
            inserted += int(result is not None)
        counts["compliance_cases_created"] = inserted

        result = db.execute(text("""
            INSERT INTO support_tickets
              (id,tenant_id,customer_ref,channel,subject,description,priority,created_by)
            VALUES ('demo-ticket-001',:tenant,'SDB-CUSTOMER-0001','web',
                    'Demo: transaction statement request',
                    'Synthetic support request. No real customer data.', 'normal',:actor)
            ON CONFLICT (id) DO NOTHING RETURNING id
        """), {"tenant": tenant_id, "actor": actor}).scalar_one_or_none()
        counts["support_tickets_created"] = int(result is not None)

        result = db.execute(text("""
            INSERT INTO risk_assessments
              (id,tenant_id,subject_type,subject_ref,risk_domain,score,rating,reasons,model_version,created_by)
            VALUES ('demo-risk-001',:tenant,'transaction','SDB-TXN-2026-0004','transactional',
                    72.00,'high',CAST(:reasons AS jsonb),'demo-heuristic-0.1',:actor)
            ON CONFLICT (id) DO NOTHING RETURNING id
        """), {"tenant": tenant_id, "actor": actor,
               "reasons": json.dumps(["Synthetic large-value transaction", "Demo review required"])}).scalar_one_or_none()
        counts["risk_assessments_created"] = int(result is not None)

        result = db.execute(text("""
            INSERT INTO fraud_cases
              (id,tenant_id,transaction_ref,risk_score,reasons,created_by)
            VALUES ('demo-fraud-001',:tenant,'SDB-TXN-2026-0004',72.00,
                    CAST(:reasons AS jsonb),:actor)
            ON CONFLICT (id) DO NOTHING RETURNING id
        """), {"tenant": tenant_id, "actor": actor,
               "reasons": json.dumps(["Synthetic pattern for analyst training", MARKER])}).scalar_one_or_none()
        counts["fraud_cases_created"] = int(result is not None)

        audit_event("demo.synthetic_data.seeded", actor, tenant_id,
                    {"marker": MARKER, "counts": counts}, db=db)
    return {"tenant_id": tenant_id, "tenant_name": settings.bootstrap_tenant_name,
            "synthetic_only": True, "marker": MARKER, "counts": counts}


if __name__ == "__main__":
    print(json.dumps(seed_demo(), indent=2))
