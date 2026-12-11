"""Idempotent synthetic data seed for the Sovereign Demo Bank showcase.

All records are fabricated. This script must never be used to seed production.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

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
    if tenant_id not in {"sovereign-demo-bank", "demo-bank"}:
        raise RuntimeError("Demo seed requires BOOTSTRAP_TENANT_ID=sovereign-demo-bank or legacy demo-bank")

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
            ("risk.analyst@example.com", os.environ.get("DEMO_RISK_PASSWORD", ""), "risk_analyst"),
            ("fraud.analyst@example.com", os.environ.get("DEMO_FRAUD_PASSWORD", ""), "fraud_analyst"),
            ("compliance.officer@example.com", os.environ.get("DEMO_COMPLIANCE_PASSWORD", ""), "compliance_officer"),
        ]
        users_created = 0
        users_synchronized = 0
        for email, password, role_key in demo_users:
            if len(password) < 16:
                raise RuntimeError(f"{role_key} demo password is missing or too short; run demo.sh to provision local credentials")
            role_id = db.execute(text(
                "SELECT id FROM roles WHERE role_key=:role AND tenant_id IS NULL"
            ), {"role": role_key}).scalar_one()
            existing = db.execute(text(
                "SELECT id FROM users WHERE lower(email)=lower(:email) AND tenant_id=:tenant FOR UPDATE"
            ), {"email": email, "tenant": tenant_id}).scalar_one_or_none()
            password_hash = hash_password(password)
            if existing:
                user_id = existing
                db.execute(text("""
                    UPDATE users SET password_hash=:password,role=:role,active=true
                    WHERE id=:id AND tenant_id=:tenant
                """), {"password": password_hash, "role": role_key,
                       "id": user_id, "tenant": tenant_id})
                db.execute(text("""
                    UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
                    WHERE user_id=:user AND tenant_id=:tenant
                """), {"user": user_id, "tenant": tenant_id})
                db.execute(text("DELETE FROM user_roles WHERE user_id=:user AND tenant_id=:tenant"),
                           {"user": user_id, "tenant": tenant_id})
                users_synchronized += 1
            else:
                user_id = str(uuid4())
                db.execute(text("""
                    INSERT INTO users(id,email,password_hash,role,tenant_id,active)
                    VALUES (:id,:email,:password,:role,:tenant,true)
                """), {"id": user_id, "email": email, "password": password_hash,
                       "role": role_key, "tenant": tenant_id})
                users_created += 1
            db.execute(text("""
                INSERT INTO user_roles(user_id,role_id,tenant_id)
                VALUES (:user,:role,:tenant) ON CONFLICT DO NOTHING
            """), {"user": user_id, "role": role_id, "tenant": tenant_id})
        counts["demo_users_created"] = users_created
        counts["demo_users_synchronized"] = users_synchronized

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

        # Expand the demo to a repeatable, deterministic 100+ account / 200 transaction portfolio.
        # Existing three showcase accounts remain; generated records use their own namespace.
        generated_accounts = []
        for i in range(1, 101):
            account_id = f"demo-bulk-account-{i:03d}"
            account_ref = f"SDB-DEMO-ACCOUNT-{i:04d}"
            account_type = ("checking", "savings", "business", "payroll", "merchant")[i % 5]
            db.execute(text("""
                INSERT INTO banking_accounts
                  (id,tenant_id,external_ref,account_type,currency,metadata,created_by)
                VALUES (:id,:tenant,:ref,:kind,'BDT',CAST(:metadata AS jsonb),:actor)
                ON CONFLICT (tenant_id,external_ref) DO NOTHING
            """), {"id": account_id, "tenant": tenant_id, "ref": account_ref,
                   "kind": account_type, "metadata": json.dumps({
                       "demo_marker": MARKER, "synthetic_customer_ref": f"SDB-CUSTOMER-{i:04d}",
                       "segment": ("retail", "sme", "corporate")[i % 3],
                       "seed_version": "demo-bank-2"
                   }), "actor": actor})
            generated_accounts.append(account_id)
        counts["generated_accounts_target"] = len(generated_accounts)
        counts["total_accounts_after_seed"] = db.execute(text(
            "SELECT count(*) FROM banking_accounts WHERE tenant_id=:tenant"
        ), {"tenant": tenant_id}).scalar_one()

        transaction_inserted = 0
        channels = ("mobile", "online", "branch", "card", "transfer", "atm", "salary", "merchant")
        for i in range(1, 195):
            account_id = generated_accounts[(i - 1) % len(generated_accounts)]
            direction = "credit" if i % 3 else "debit"
            amount = str(500 + ((i * 7919) % 850000))
            occurred = now - timedelta(hours=(i * 7) % (24 * 180))
            result = db.execute(text("""
                INSERT INTO banking_transactions
                  (id,tenant_id,account_id,external_ref,amount,currency,direction,occurred_at,
                   channel,counterparty_ref,metadata,created_by)
                VALUES (:id,:tenant,:account,:ref,:amount,'BDT',:direction,:occurred,
                        :channel,:counterparty,CAST(:metadata AS jsonb),:actor)
                ON CONFLICT (tenant_id,external_ref) DO NOTHING RETURNING id
            """), {"id": f"demo-bulk-tx-{i:04d}", "tenant": tenant_id,
                   "account": account_id, "ref": f"SDB-DEMO-TXN-{i:05d}",
                   "amount": amount, "direction": direction, "occurred": occurred,
                   "channel": channels[i % len(channels)],
                   "counterparty": f"SDB-SYNTHETIC-CP-{(i * 17) % 83:04d}",
                   "metadata": json.dumps({"demo_marker": MARKER, "scenario": (
                       "structuring" if i % 29 == 0 else
                       "velocity" if i % 17 == 0 else
                       "cross_border" if i % 13 == 0 else "routine"
                   )}), "actor": actor}).scalar_one_or_none()
            transaction_inserted += int(result is not None)
        counts["generated_transactions_target"] = 194
        counts["generated_transactions_created"] = transaction_inserted
        counts["total_transactions_after_seed"] = db.execute(text(
            "SELECT count(*) FROM banking_transactions WHERE tenant_id=:tenant"
        ), {"tenant": tenant_id}).scalar_one()

        # Synthetic AML/KYC, sanctions, PEP and trade-based-ML review cases.
        compliance_inserted = 0
        case_types = ("aml", "kyc", "sanctions", "pep", "regulatory")
        severities = ("low", "medium", "high", "critical")
        for i in range(1, 26):
            case_type = case_types[(i - 1) % len(case_types)]
            case_ref = f"SDB-CUSTOMER-{((i * 7) % 100) + 1:04d}"
            result = db.execute(text("""
                INSERT INTO compliance_cases
                  (id,tenant_id,case_type,subject_ref,severity,status,summary,evidence,created_by)
                VALUES (:id,:tenant,:kind,:subject,:severity,:status,:summary,CAST(:evidence AS jsonb),:actor)
                ON CONFLICT (id) DO NOTHING RETURNING id
            """), {"id": f"demo-compliance-bulk-{i:03d}", "tenant": tenant_id,
                   "kind": case_type, "subject": case_ref, "severity": severities[(i - 1) % 4],
                   "status": ("open", "investigating", "escalated")[(i - 1) % 3],
                   "summary": f"Synthetic {case_type.upper()} scenario {i:03d}; analyst review required; no real-world allegation.",
                   "evidence": json.dumps([{"kind": "synthetic_scenario", "marker": MARKER,
                                            "scenario_id": f"SCN-{i:04d}",
                                            "note": "Training evidence only; not a real customer record."}]),
                   "actor": actor}).scalar_one_or_none()
            compliance_inserted += int(result is not None)
        counts["generated_compliance_cases_created"] = compliance_inserted

        risk_inserted = 0
        fraud_inserted = 0
        for i in range(1, 21):
            tx_ref = f"SDB-DEMO-TXN-{i:05d}"
            score = 30 + (i * 7) % 68
            result = db.execute(text("""
                INSERT INTO risk_assessments
                  (id,tenant_id,subject_type,subject_ref,risk_domain,score,rating,reasons,model_version,created_by)
                VALUES (:id,:tenant,'transaction',:subject,'transactional',:score,:rating,
                        CAST(:reasons AS jsonb),'demo-rules-2.0',:actor)
                ON CONFLICT (id) DO NOTHING RETURNING id
            """), {"id": f"demo-risk-bulk-{i:03d}", "tenant": tenant_id,
                   "subject": tx_ref, "score": score,
                   "rating": ("low" if score < 40 else "medium" if score < 60 else "high" if score < 85 else "critical"),
                   "reasons": json.dumps(["Synthetic scenario score", "Requires independent human review", MARKER]),
                   "actor": actor}).scalar_one_or_none()
            risk_inserted += int(result is not None)
            result = db.execute(text("""
                INSERT INTO fraud_cases
                  (id,tenant_id,transaction_ref,risk_score,reasons,created_by)
                VALUES (:id,:tenant,:tx,:score,CAST(:reasons AS jsonb),:actor)
                ON CONFLICT (id) DO NOTHING RETURNING id
            """), {"id": f"demo-fraud-bulk-{i:03d}", "tenant": tenant_id,
                   "tx": tx_ref, "score": score,
                   "reasons": json.dumps(["Synthetic velocity/behavior scenario",
                                          "Not a confirmed fraud finding", MARKER]),
                   "actor": actor}).scalar_one_or_none()
            fraud_inserted += int(result is not None)
        counts["risk_assessments_created_bulk"] = risk_inserted
        counts["fraud_cases_created_bulk"] = fraud_inserted

        # Credit portfolio: applications are advisory and never auto-approved or disbursed.
        loan_inserted = 0
        loan_products = ("personal", "home", "auto", "agriculture", "working_capital", "term_loan")
        for i in range(1, 16):
            result = db.execute(text("""
                INSERT INTO loan_applications
                  (id,tenant_id,application_ref,customer_ref,account_id,product_type,
                   requested_amount,currency,tenor_months,annual_rate,purpose,status,
                   risk_score,metadata,created_by)
                VALUES (:id,:tenant,:ref,:customer,:account,:product,:amount,'BDT',
                        :tenor,:rate,:purpose,:status,:score,CAST(:metadata AS jsonb),:actor)
                ON CONFLICT (tenant_id,application_ref) DO NOTHING RETURNING id
            """), {"id": f"demo-loan-{i:03d}", "tenant": tenant_id,
                   "ref": f"SDB-LOAN-2026-{i:05d}",
                   "customer": f"SDB-CUSTOMER-{i:04d}",
                   "account": generated_accounts[(i - 1) % 100],
                   "product": loan_products[(i - 1) % len(loan_products)],
                   "amount": str(100000 + i * 275000), "tenor": (12, 24, 36, 60, 120)[i % 5],
                   "rate": str(8.5 + (i % 6) * 0.75),
                   "purpose": ("SME working capital", "agricultural equipment",
                               "residential purchase", "education and household needs")[i % 4],
                   "status": ("submitted", "under_review", "approved_pending_human")[i % 3],
                   "score": str(25 + (i * 11) % 70),
                   "metadata": json.dumps({"demo_marker": MARKER,
                                           "decision_notice": "Human credit committee decision required",
                                           "collateral": "synthetic training description"}),
                   "actor": actor}).scalar_one_or_none()
            loan_inserted += int(result is not None)
        counts["loan_applications_created"] = loan_inserted

        # Trade finance: draft/review LC instruments with synthetic counterparties only.
        lc_inserted = 0
        for i in range(1, 11):
            result = db.execute(text("""
                INSERT INTO letters_of_credit
                  (id,tenant_id,lc_ref,applicant_ref,beneficiary_name,issuing_account_id,
                   amount,currency,lc_type,issue_date,expiry_date,latest_shipment_date,
                   goods_description,status,country_of_origin,metadata,created_by)
                VALUES (:id,:tenant,:ref,:applicant,:beneficiary,:account,:amount,'USD',
                        :kind,:issued,:expiry,:shipment,:goods,:status,:country,
                        CAST(:metadata AS jsonb),:actor)
                ON CONFLICT (tenant_id,lc_ref) DO NOTHING RETURNING id
            """), {"id": f"demo-lc-{i:03d}", "tenant": tenant_id,
                   "ref": f"SDB-LC-2026-{i:05d}", "applicant": f"SDB-CUSTOMER-{i:04d}",
                   "beneficiary": f"Synthetic Export House {i:02d}",
                   "account": generated_accounts[(i * 3) % 100],
                   "amount": str(15000 + i * 12500), "kind": ("sight", "usance", "standby")[i % 3],
                   "issued": (now - timedelta(days=i * 3)).date(),
                   "expiry": (now + timedelta(days=90 + i * 7)).date(),
                   "shipment": (now + timedelta(days=45 + i * 4)).date(),
                   "goods": ("Textile machinery", "Agricultural inputs", "Solar equipment",
                             "Industrial raw materials")[i % 4],
                   "status": ("draft", "under_review", "issued_pending_human")[i % 3],
                   "country": ("BD", "SG", "MY", "JP")[i % 4],
                   "metadata": json.dumps({"demo_marker": MARKER,
                                           "documents": ["commercial_invoice", "packing_list", "bill_of_lading"],
                                           "sanctions_screening": "simulated_pending_human_review"}),
                   "actor": actor}).scalar_one_or_none()
            lc_inserted += int(result is not None)
        counts["letters_of_credit_created"] = lc_inserted

        # Investigations link to synthetic compliance alerts; all dispositions remain human-owned.
        investigation_inserted = 0
        for i in range(1, 16):
            case_id = f"demo-compliance-bulk-{i:03d}"
            result = db.execute(text("""
                INSERT INTO investigations
                  (id,tenant_id,investigation_ref,investigation_type,subject_ref,linked_case_id,
                   priority,status,findings,actions,assigned_to,created_by)
                VALUES (:id,:tenant,:ref,:kind,:subject,:case,:priority,:status,
                        CAST(:findings AS jsonb),CAST(:actions AS jsonb),:assignee,:actor)
                ON CONFLICT (tenant_id,investigation_ref) DO NOTHING RETURNING id
            """), {"id": f"demo-investigation-{i:03d}", "tenant": tenant_id,
                   "ref": f"SDB-INV-2026-{i:05d}",
                   "kind": ("aml", "fraud", "kyc", "sanctions", "trade_based_ml")[i % 5],
                   "subject": f"SDB-CUSTOMER-{((i * 7) % 100) + 1:04d}",
                   "case": case_id, "priority": ("normal", "high", "critical")[i % 3],
                   "status": ("open", "evidence_gathering", "analysis")[i % 3],
                   "findings": json.dumps([{"finding": "Synthetic pattern requires corroboration",
                                            "marker": MARKER, "confidence": "unvalidated"}]),
                   "actions": json.dumps(["Review source documents", "Obtain independent analyst sign-off"]),
                   "assignee": None, "actor": actor}).scalar_one_or_none()
            investigation_inserted += int(result is not None)
        counts["investigations_created"] = investigation_inserted

        audit_event("demo.synthetic_data.seeded", actor, tenant_id,
                    {"marker": MARKER, "counts": counts}, db=db)
    return {"tenant_id": tenant_id, "tenant_name": settings.bootstrap_tenant_name,
            "synthetic_only": True, "marker": MARKER, "counts": counts}


if __name__ == "__main__":
    print(json.dumps(seed_demo(), indent=2))
