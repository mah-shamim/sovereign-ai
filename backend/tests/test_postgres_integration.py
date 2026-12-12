import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DBAPIError
from app.core.db import engine, db_session
from app.core.audit import audit_event
from app.core.config import settings

def test_alembic_schema_and_rls_tenant_isolation():
    assert engine.dialect.name == "postgresql"
    command.upgrade(Config("alembic.ini"), "head")
    inspector = inspect(engine)
    expected = {"tenants", "users", "ai_documents", "data_import_jobs", "financial_alerts", "audit_events",
                "roles", "permissions", "role_permissions", "user_roles", "user_sessions",
                "approval_requests", "approval_decisions", "ai_prompt_templates", "ai_execution_traces",
                "ai_document_chunks", "document_acl", "document_ingestion_jobs", "banking_accounts", "banking_transactions",
                "compliance_cases", "support_tickets", "risk_assessments", "fraud_cases", "auth_login_attempts", "mfa_recovery_codes", "document_quarantine_evidence",
                "password_reset_tokens", "password_reset_attempts", "email_outbox", "oidc_mfa_challenges",
                "sanctions_source_snapshots", "sanctions_records", "sanctions_screening_queries",
                "model_releases", "active_model_releases", "model_governance_audit", "data_lineage_events",
                "demo_portfolio_customers", "demo_portfolio_accounts", "demo_portfolio_loans",
                "demo_portfolio_letters_of_credit", "banker_api_nonces", "banker_ingested_transactions", "banker_ingested_statements"}
    assert expected.issubset(set(inspector.get_table_names()))
    with engine.begin() as connection:
        role = connection.execute(text("SELECT rolsuper,rolbypassrls FROM pg_roles WHERE rolname=current_user")).one()
        assert role.rolsuper is False and role.rolbypassrls is False
        connection.execute(text("INSERT INTO tenants(id,name) VALUES ('rls-a','A'),('rls-b','B') ON CONFLICT DO NOTHING"))
    with db_session("rls-a") as db:
        db.execute(text("INSERT INTO users(id,email,password_hash,role,tenant_id) VALUES ('user-a','a@rls.test','x','employee','rls-a') ON CONFLICT DO NOTHING"))
        db.execute(text("INSERT INTO ai_documents(id,tenant_id,title,content) VALUES ('doc-a','rls-a','A','secret A') ON CONFLICT DO NOTHING"))
        audit_event("test.event", "user-a", "rls-a", {"case": "a"}, db=db)
    with db_session("rls-b") as db:
        db.execute(text("INSERT INTO users(id,email,password_hash,role,tenant_id) VALUES ('user-b','b@rls.test','x','employee','rls-b') ON CONFLICT DO NOTHING"))
        db.execute(text("INSERT INTO ai_documents(id,tenant_id,title,content) VALUES ('doc-b','rls-b','B','secret B') ON CONFLICT DO NOTHING"))
    with db_session("rls-a") as db:
        db.execute(text("""INSERT INTO document_acl(id,tenant_id,document_id,principal_type,principal_id,permission,granted_by)
          VALUES ('acl-a','rls-a','doc-a','user','user-a','admin','user-a') ON CONFLICT DO NOTHING"""))
        assert db.execute(text("SELECT id FROM ai_documents")).scalars().all() == ["doc-a"]
        assert db.execute(text("SELECT id FROM users")).scalars().all() == ["user-a"]
        assert db.execute(text("SELECT id FROM document_acl")).scalars().all() == ["acl-a"]
    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM document_acl")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM document_quarantine_evidence")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM document_ingestion_jobs")).scalar_one() == 0
    with db_session() as db:
        assert db.execute(text("SELECT count(*) FROM ai_documents")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM users")).scalar_one() == 0
    with db_session(auth_lookup=True) as db:
        assert db.execute(text("SELECT count(*) FROM users WHERE id IN ('user-a','user-b')")).scalar_one() == 2
    with pytest.raises(Exception):
        with db_session("rls-a") as db:
            db.execute(text("INSERT INTO ai_documents(id,tenant_id,title,content) VALUES ('bad-doc','rls-b','bad','cross tenant')"))
    with pytest.raises(Exception):
        with db_session("rls-a") as db:
            db.execute(text("UPDATE audit_events SET action='tampered' WHERE tenant_id='rls-a'"))


def test_business_domain_tables_enforce_tenant_rls():
    inspector = inspect(engine)
    for table in ("banking_accounts", "banking_transactions", "compliance_cases",
                  "support_tickets", "risk_assessments", "fraud_cases"):
        assert inspector.has_table(table)
    with db_session("rls-a") as db:
        assert db.execute(text("SELECT count(*) FROM banking_accounts WHERE tenant_id='rls-b'")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM compliance_cases WHERE tenant_id='rls-b'")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM support_tickets WHERE tenant_id='rls-b'")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM risk_assessments WHERE tenant_id='rls-b'")).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM fraud_cases WHERE tenant_id='rls-b'")).scalar_one() == 0


def test_database_login_throttle_is_shared_and_cleared():
    from app.core.login_guard import is_login_limited, record_login_failure, clear_login_failures
    email = "red-team-throttle@integration.test"
    ip = "198.51.100.42"
    with db_session() as db:
        clear_login_failures(db, email, ip)
        assert not is_login_limited(db, email, ip)
        for _ in range(5):
            record_login_failure(db, email, ip)
        assert is_login_limited(db, email, ip)
        clear_login_failures(db, email, ip)
        assert not is_login_limited(db, email, ip)


def test_mfa_recovery_code_is_tenant_scoped_and_single_use():
    import hashlib
    raw_code = "single-use-recovery-code-98765"
    digest = hashlib.sha256(raw_code.encode()).hexdigest()
    with db_session("rls-a") as db:
        db.execute(text("""INSERT INTO mfa_recovery_codes(id,tenant_id,user_id,code_hash)
          VALUES ('recovery-a','rls-a','user-a',:hash) ON CONFLICT DO NOTHING"""), {"hash": digest})
        consumed = db.execute(text("""DELETE FROM mfa_recovery_codes
          WHERE tenant_id='rls-a' AND user_id='user-a' AND code_hash=:hash
          AND used_at IS NULL RETURNING id"""), {"hash": digest}).first()
        assert consumed is not None
        again = db.execute(text("""DELETE FROM mfa_recovery_codes
          WHERE tenant_id='rls-a' AND user_id='user-a' AND code_hash=:hash
          AND used_at IS NULL RETURNING id"""), {"hash": digest}).first()
        assert again is None
    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM mfa_recovery_codes WHERE id='recovery-a'")).scalar_one() == 0


def test_quarantine_metadata_is_tenant_isolated_and_auditable():
    with db_session("rls-a") as db:
        db.execute(text("""INSERT INTO document_quarantine_evidence
          (id,tenant_id,sha256,size_bytes,original_filename,media_type,reason,storage_key)
          VALUES ('evidence-a','rls-a',:hash,12,'invoice.pdf','application/pdf','clamav_detected','evidence-a.sqa')
          ON CONFLICT DO NOTHING"""), {"hash": "a" * 64})
        assert db.execute(text("SELECT count(*) FROM document_quarantine_evidence")).scalar_one() == 1
    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM document_quarantine_evidence")).scalar_one() == 0
    with db_session() as db:
        assert db.execute(text("SELECT count(*) FROM document_quarantine_evidence")).scalar_one() == 0



def test_quarantine_retention_purges_expired_but_preserves_legal_hold(tmp_path):
    from uuid import uuid4
    from app.core.quarantine_retention import purge_expired_once

    expired_id = str(uuid4())
    held_id = str(uuid4())
    expired_file = tmp_path / (expired_id + ".sqa")
    held_file = tmp_path / (held_id + ".sqa")
    expired_file.write_bytes(b"encrypted-expired-evidence")
    held_file.write_bytes(b"encrypted-held-evidence")
    with db_session("rls-a") as db:
        for evidence_id, held in ((expired_id, False), (held_id, True)):
            db.execute(text("""INSERT INTO document_quarantine_evidence
              (id,tenant_id,sha256,size_bytes,original_filename,media_type,reason,storage_key,
               expires_at,legal_hold,legal_hold_reason)
              VALUES (:id,'rls-a',:hash,20,'evidence.pdf','application/pdf','clamav_detected',
                      :key,now()-interval '1 day',:held,:reason)"""),
              {"id": evidence_id, "hash": "b" * 64, "key": evidence_id + ".sqa",
               "held": held, "reason": "Litigation preservation requirement" if held else None})

    result = purge_expired_once(str(tmp_path))
    assert result["marked"] >= 1
    assert result["deleted"] >= 1
    assert not expired_file.exists()
    assert held_file.exists()
    with db_session("rls-a") as db:
        assert db.execute(text("SELECT count(*) FROM document_quarantine_evidence WHERE id=:id"),
                          {"id": expired_id}).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM document_quarantine_evidence WHERE id=:id AND legal_hold=TRUE"),
                          {"id": held_id}).scalar_one() == 1
        assert db.execute(text("""SELECT count(*) FROM audit_events
          WHERE tenant_id='rls-a' AND action='documents.quarantine.purged'
            AND details->>'evidence_id'=:id"""), {"id": expired_id}).scalar_one() == 1


def test_quarantine_retention_rejects_untrusted_storage_keys(tmp_path):
    import pytest
    from app.core.quarantine_retention import _evidence_path
    from uuid import uuid4

    evidence_id = str(uuid4())
    with pytest.raises(ValueError):
        _evidence_path("../outside.sqa", evidence_id, str(tmp_path))
    with pytest.raises(ValueError):
        _evidence_path("other.sqa", evidence_id, str(tmp_path))


def test_email_outbox_is_tenant_scoped_and_ciphertext_only():
    from uuid import uuid4
    message_id = str(uuid4())
    token_id = str(uuid4())
    ciphertext = bytes([1]) * 64
    with db_session("rls-a") as db:
        db.execute(text("""
          INSERT INTO password_reset_tokens(id,tenant_id,user_id,token_hash,expires_at)
          VALUES (:token,'rls-a','user-a',:hash,now()+interval '10 minutes')
        """), {"token": token_id, "hash": "a" * 64})
        db.execute(text("""
          INSERT INTO email_outbox(id,tenant_id,user_id,reset_token_id,payload_ciphertext,expires_at)
          VALUES (:id,'rls-a','user-a',:token,:payload,now()+interval '10 minutes')
        """), {"id": message_id, "token": token_id, "payload": ciphertext})
        row = db.execute(text("""
          SELECT payload_ciphertext,status FROM email_outbox WHERE id=:id
        """), {"id": message_id}).one()
        assert bytes(row.payload_ciphertext) == ciphertext
        assert row.status == "queued"
    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM email_outbox WHERE id=:id"),
                          {"id": message_id}).scalar_one() == 0
    with db_session() as db:
        assert db.execute(text("SELECT count(*) FROM email_outbox WHERE id=:id"),
                          {"id": message_id}).scalar_one() == 0


def test_password_reset_tokens_are_tenant_scoped_one_time_and_revoke_sessions():
    import hashlib
    from uuid import uuid4
    from datetime import datetime, timedelta, timezone
    from app.core.security import hash_password, verify_password

    user_id = "user-a"
    tenant_id = "rls-a"
    token_id = str(uuid4())
    session_id = str(uuid4())
    raw_token = "integration-reset-token-" + uuid4().hex
    digest = hashlib.sha256(raw_token.encode()).hexdigest()
    with db_session(tenant_id) as db:
        db.execute(text("""
          INSERT INTO password_reset_tokens(id,tenant_id,user_id,token_hash,expires_at)
          VALUES (:id,:tenant,:user,:hash,:expires)
        """), {"id": token_id, "tenant": tenant_id, "user": user_id, "hash": digest,
               "expires": datetime.now(timezone.utc) + timedelta(minutes=20)})
        db.execute(text("""
          INSERT INTO user_sessions(id,user_id,tenant_id,refresh_token_hash,expires_at)
          VALUES (:id,:user,:tenant,:hash,:expires)
        """), {"id": session_id, "user": user_id, "tenant": tenant_id,
               "hash": hashlib.sha256(uuid4().hex.encode()).hexdigest(),
               "expires": datetime.now(timezone.utc) + timedelta(days=1)})

    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM password_reset_tokens WHERE id=:id"),
                          {"id": token_id}).scalar_one() == 0

    with db_session(auth_lookup=True) as db:
        row = db.execute(text("""
          SELECT id,tenant_id,user_id FROM password_reset_tokens
          WHERE token_hash=:hash AND used_at IS NULL AND expires_at > now()
          FOR UPDATE
        """), {"hash": digest}).mappings().first()
        assert row and row["tenant_id"] == tenant_id
        db.execute(text("SELECT set_config('app.tenant_id',:tenant,true)"), {"tenant": tenant_id})
        db.execute(text("SELECT set_config('app.auth_lookup','false',true)"))
        consumed = db.execute(text("""
          UPDATE password_reset_tokens SET used_at=now()
          WHERE id=:id AND tenant_id=:tenant AND used_at IS NULL AND expires_at > now()
          RETURNING id
        """), {"id": token_id, "tenant": tenant_id}).first()
        assert consumed is not None
        new_hash = hash_password("New-secure-password-123!")
        db.execute(text("UPDATE users SET password_hash=:hash WHERE id=:user AND tenant_id=:tenant"),
                   {"hash": new_hash, "user": user_id, "tenant": tenant_id})
        db.execute(text("""
          UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
          WHERE user_id=:user AND tenant_id=:tenant
        """), {"user": user_id, "tenant": tenant_id})
        again = db.execute(text("""
          UPDATE password_reset_tokens SET used_at=now()
          WHERE id=:id AND tenant_id=:tenant AND used_at IS NULL AND expires_at > now()
          RETURNING id
        """), {"id": token_id, "tenant": tenant_id}).first()
        assert again is None

    with db_session(tenant_id) as db:
        assert verify_password("New-secure-password-123!",
            db.execute(text("SELECT password_hash FROM users WHERE id=:id"),
                       {"id": user_id}).scalar_one())
        assert db.execute(text("SELECT revoked_at FROM user_sessions WHERE id=:id"),
                          {"id": session_id}).scalar_one() is not None


def test_oidc_mfa_challenge_is_tenant_scoped_limited_and_single_use():
    import hashlib
    from uuid import uuid4
    challenge_id = str(uuid4())
    challenge = "opaque-oidc-mfa-challenge-" + str(uuid4())
    digest = hashlib.sha256(challenge.encode()).hexdigest()
    with db_session("rls-a") as db:
        db.execute(text("""INSERT INTO oidc_mfa_challenges
          (id,tenant_id,user_id,challenge_hash,expires_at)
          VALUES (:id,'rls-a','user-a',:hash,now()+interval '5 minutes')"""),
          {"id":challenge_id,"hash":digest})
        db.execute(text("""UPDATE oidc_mfa_challenges SET attempts=attempts+1,
          used_at=CASE WHEN attempts+1>=5 THEN now() ELSE used_at END
          WHERE id=:id"""),{"id":challenge_id})
        row=db.execute(text("""SELECT attempts,used_at FROM oidc_mfa_challenges
          WHERE id=:id AND used_at IS NULL"""),{"id":challenge_id}).one()
        assert row.attempts == 1 and row.used_at is None
        db.execute(text("UPDATE oidc_mfa_challenges SET used_at=now() WHERE id=:id"),{"id":challenge_id})
        assert db.execute(text("""SELECT count(*) FROM oidc_mfa_challenges
          WHERE id=:id AND used_at IS NULL"""),{"id":challenge_id}).scalar_one() == 0
    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM oidc_mfa_challenges WHERE id=:id"),
                          {"id":challenge_id}).scalar_one() == 0


def test_oidc_totp_counter_is_monotonic_per_user():
    with db_session("rls-a") as db:
        db.execute(text("UPDATE users SET mfa_last_totp_counter=NULL WHERE id='user-a'"))
        first = db.execute(text("""UPDATE users SET mfa_last_totp_counter=100
          WHERE id='user-a' AND (mfa_last_totp_counter IS NULL OR mfa_last_totp_counter<100)
          RETURNING id""")).first()
        replay = db.execute(text("""UPDATE users SET mfa_last_totp_counter=100
          WHERE id='user-a' AND (mfa_last_totp_counter IS NULL OR mfa_last_totp_counter<100)
          RETURNING id""")).first()
        older = db.execute(text("""UPDATE users SET mfa_last_totp_counter=99
          WHERE id='user-a' AND (mfa_last_totp_counter IS NULL OR mfa_last_totp_counter<99)
          RETURNING id""")).first()
        assert first is not None and replay is None and older is None


def test_banking_transaction_ingestion_is_idempotent_and_rejects_reference_reuse():
    from datetime import datetime, timezone
    from decimal import Decimal
    from uuid import uuid4
    from fastapi import HTTPException
    from app.routers.business_domains import TransactionCreate, create_transaction

    account_id = str(uuid4())
    external_ref = "integration-" + uuid4().hex
    with db_session("rls-a") as db:
        db.execute(text("""INSERT INTO users(id,email,password_hash,role,tenant_id)
          VALUES ('user-a','a@rls.test','x','employee','rls-a')
          ON CONFLICT (id) DO NOTHING"""))
        db.execute(text("""INSERT INTO banking_accounts
          (id,tenant_id,external_ref,account_type,currency,created_by)
          VALUES (:id,'rls-a',:ref,'current','BDT','user-a')"""),
          {"id": account_id, "ref": "account-" + uuid4().hex})

    occurred_at = datetime.now(timezone.utc).replace(microsecond=0)
    payload = TransactionCreate(
        external_ref=external_ref, account_id=account_id, amount=Decimal("125.00"),
        currency="BDT", direction="debit", occurred_at=occurred_at,
        channel="api", counterparty_ref="merchant-123", metadata={"source": "test"},
    )
    actor = {"tenant": "rls-a", "sub": "user-a"}
    first = create_transaction(payload, actor)
    replay = create_transaction(payload, actor)
    assert first["id"] == replay["id"]
    assert first["idempotent_replay"] is False
    assert replay["idempotent_replay"] is True

    conflicting = payload.model_copy(update={"amount": Decimal("126.00")})
    with pytest.raises(HTTPException) as error:
        create_transaction(conflicting, actor)
    assert error.value.status_code == 409

    with db_session("rls-a") as db:
        assert db.execute(text("""SELECT count(*) FROM banking_transactions
          WHERE tenant_id='rls-a' AND external_ref=:ref"""), {"ref": external_ref}).scalar_one() == 1


def test_approval_requests_expire_and_remain_tenant_scoped():
    from uuid import uuid4
    approval_id = str(uuid4())
    with db_session("rls-a") as db:
        db.execute(text("""INSERT INTO approval_requests
          (id,tenant_id,requester_id,action_type,resource_type,resource_id,reason,expires_at)
          VALUES (:id,'rls-a','user-a','test.action','test','resource-1','integration test',
                  now()-interval '1 second')"""), {"id": approval_id})
        row = db.execute(text("""SELECT status,expires_at FROM approval_requests
          WHERE id=:id AND tenant_id='rls-a'"""), {"id": approval_id}).one()
        assert row.status == "pending" and row.expires_at is not None
        expired = db.execute(text("""UPDATE approval_requests SET status='expired'
          WHERE id=:id AND tenant_id='rls-a' AND status='pending' AND expires_at<=now()
          RETURNING id"""), {"id": approval_id}).first()
        assert expired is not None
        assert db.execute(text("SELECT status FROM approval_requests WHERE id=:id"),
                          {"id": approval_id}).scalar_one() == "expired"
        late_decision = db.execute(text("""UPDATE approval_requests SET status='approved'
          WHERE id=:id AND tenant_id='rls-a' AND status='pending' AND expires_at>now()
          RETURNING id"""), {"id": approval_id}).first()
        assert late_decision is None
    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM approval_requests WHERE id=:id"),
                          {"id": approval_id}).scalar_one() == 0


def test_global_sanctions_reference_data_is_shared_readonly_and_history_is_tenant_scoped():
    import os
    from uuid import uuid4
    from sqlalchemy import create_engine

    snapshot_id = str(uuid4())
    record_id = str(uuid4())
    screening_id = str(uuid4())
    admin_engine = create_engine(os.environ["MIGRATION_DATABASE_URL"], future=True)
    try:
        with admin_engine.begin() as connection:
            connection.execute(text("""
              INSERT INTO sanctions_source_snapshots
                (id,source_id,status,payload_sha256,record_count,parser_version)
              VALUES (:id,'TEST_SOURCE','active',:hash,1,'integration-test')
            """), {"id": snapshot_id, "hash": "a" * 64})
            connection.execute(text("""
              INSERT INTO sanctions_records
                (id,source_id,source_record_id,snapshot_id,entity_type,primary_name,
                 jurisdiction,list_id,payload_sha256,payload)
              VALUES (:id,'TEST_SOURCE','TEST-001',:snapshot,'person','Sanctions Test Name',
                      'ZZ','Test List',:hash,'{"name":"Sanctions Test Name"}'::jsonb)
            """), {"id": record_id, "snapshot": snapshot_id, "hash": "b" * 64})
    finally:
        admin_engine.dispose()

    with db_session("rls-a") as db:
        assert db.execute(text("SELECT count(*) FROM sanctions_records WHERE id=:id"),
                          {"id": record_id}).scalar_one() == 1
        db.execute(text("""
          INSERT INTO sanctions_screening_queries
            (id,tenant_id,actor_id,subject_type,subject_name,identifiers,outcome,candidate_count)
          VALUES (:id,'rls-a','user-a','person','Private Screening Subject','[]'::jsonb,
                  'possible_match',1)
        """), {"id": screening_id})
        assert db.execute(text("""
          SELECT has_table_privilege(current_user,'sanctions_records','INSERT')
        """)).scalar_one() is False

    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM sanctions_records WHERE id=:id"),
                          {"id": record_id}).scalar_one() == 1
        assert db.execute(text("SELECT count(*) FROM sanctions_screening_queries WHERE id=:id"),
                          {"id": screening_id}).scalar_one() == 0

    with db_session("rls-a") as db:
        assert db.execute(text("SELECT count(*) FROM sanctions_screening_queries WHERE id=:id"),
                          {"id": screening_id}).scalar_one() == 1


def test_synthetic_demo_seed_is_idempotent_and_tenant_scoped(monkeypatch):
    import os
    from types import SimpleNamespace
    from app.core.security import hash_password
    from app.scripts import seed_demo

    tenant = "sovereign-demo-bank"
    admin_email = "admin@example.com"
    monkeypatch.setattr(seed_demo, "settings", SimpleNamespace(
        environment="development",
        bootstrap_tenant_id=tenant,
        bootstrap_admin_email=admin_email,
        bootstrap_tenant_name="Sovereign Demo Bank (Synthetic)",
    ))
    monkeypatch.setenv("DEMO_RISK_PASSWORD", "integration-risk-demo-password")
    monkeypatch.setenv("DEMO_FRAUD_PASSWORD", "integration-fraud-demo-password")
    monkeypatch.setenv("DEMO_COMPLIANCE_PASSWORD", "integration-compliance-demo-password")

    with db_session() as db:
        db.execute(text("""
            INSERT INTO tenants(id,name) VALUES (:tenant,'Sovereign Demo Bank (Synthetic)')
            ON CONFLICT (id) DO NOTHING
        """), {"tenant": tenant})
    with db_session(tenant) as db:
        role_id = db.execute(text(
            "SELECT id FROM roles WHERE role_key='platform_admin' AND tenant_id IS NULL"
        )).scalar_one()
        db.execute(text("""
            INSERT INTO users(id,email,password_hash,role,tenant_id,active)
            VALUES ('demo-seed-admin',:email,:password,'platform_admin',:tenant,true)
            ON CONFLICT DO NOTHING
        """), {"email": admin_email, "password": hash_password("integration-admin-demo-password"),
               "tenant": tenant})
        db.execute(text("""
            INSERT INTO user_roles(user_id,role_id,tenant_id)
            VALUES ('demo-seed-admin',:role,:tenant) ON CONFLICT DO NOTHING
        """), {"role": role_id, "tenant": tenant})

    first = seed_demo.seed_demo()
    second = seed_demo.seed_demo()
    assert first["synthetic_only"] is True
    assert first["marker"] == "SYNTHETIC_DEMO_ONLY"
    assert second["counts"]["accounts_created"] == 0
    assert second["counts"]["transactions_created"] == 0
    with db_session(tenant) as db:
        assert db.execute(text("SELECT count(*) FROM banking_accounts")).scalar_one() == 103
        assert db.execute(text("SELECT count(*) FROM banking_transactions")).scalar_one() == 200
        assert db.execute(text("SELECT count(*) FROM compliance_cases")).scalar_one() == 27
        assert db.execute(text("SELECT count(*) FROM support_tickets")).scalar_one() == 1
        assert db.execute(text("SELECT count(*) FROM risk_assessments")).scalar_one() == 21
        assert db.execute(text("SELECT count(*) FROM fraud_cases")).scalar_one() == 21
        assert db.execute(text("SELECT count(*) FROM users WHERE email LIKE '%@example.com'")).scalar_one() == 4
        assert db.execute(text("SELECT count(*) FROM loan_applications")).scalar_one() == 15
        assert db.execute(text("SELECT count(*) FROM letters_of_credit")).scalar_one() == 10
        assert db.execute(text("SELECT count(*) FROM investigations")).scalar_one() == 15


def test_durable_model_registry_is_tenant_scoped_and_auditable():
    import hashlib
    from uuid import uuid4
    from app.governance.model_registry import ModelRegistry, ModelRelease, ReleaseState
    from app.governance.sqlalchemy_store import SQLAlchemyRegistryStore

    tenant = "rls-a"
    suffix = uuid4().hex
    model_name = "integration-model-" + suffix
    author = "registry-author-" + suffix
    approver = "registry-approver-" + suffix
    with db_session(tenant) as db:
        db.execute(text("""INSERT INTO users(id,email,password_hash,role,tenant_id)
          VALUES (:author,:author_email,'x','employee',:tenant),
                 (:approver,:approver_email,'x','employee',:tenant)"""),
          {"author": author, "author_email": author + "@test.local",
           "approver": approver, "approver_email": approver + "@test.local", "tenant": tenant})

    digest = lambda value: hashlib.sha256(value.encode()).hexdigest()
    store = SQLAlchemyRegistryStore()
    registry = ModelRegistry(store)
    release = ModelRelease(tenant, model_name, "1.0.0", digest("artifact"),
                           digest("prompt"), "benchmark-2026-01", True, author)
    registry.register(release)
    assert store.get(tenant, model_name, "1.0.0").state == ReleaseState.DRAFT
    approved = registry.approve(tenant, model_name, "1.0.0", approver)
    assert approved.state == ReleaseState.APPROVED
    registry.activate(tenant, model_name, "1.0.0")
    assert store.get_active(tenant, model_name) == "1.0.0"

    with db_session("rls-b") as db:
        assert db.execute(text("""SELECT count(*) FROM model_releases
          WHERE tenant_id=:tenant AND model_name=:name"""),
          {"tenant": tenant, "name": model_name}).scalar_one() == 0
        assert db.execute(text("""SELECT count(*) FROM model_governance_audit
          WHERE tenant_id=:tenant"""), {"tenant": tenant}).scalar_one() == 0

    with db_session(tenant) as db:
        rows = db.execute(text("""SELECT previous_hash,event_hash FROM model_governance_audit
          WHERE event->>'model_name'=:name ORDER BY id"""), {"name": model_name}).all()
        assert len(rows) == 3
        assert rows[0].previous_hash == "0" * 64
        assert rows[1].previous_hash == rows[0].event_hash
        assert rows[2].previous_hash == rows[1].event_hash


def test_durable_data_lineage_persists_verifies_and_isolates_tenants():
    from uuid import uuid4
    from app.security.sqlalchemy_lineage import SQLAlchemyLineageChain

    tenant_a = "lineage-a-" + uuid4().hex[:12]
    tenant_b = "lineage-b-" + uuid4().hex[:12]
    with engine.begin() as connection:
        connection.execute(text(
            "INSERT INTO tenants(id,name) VALUES (:a,:an),(:b,:bn)"
        ), {"a": tenant_a, "an": "Lineage A", "b": tenant_b, "bn": "Lineage B"})

    chain = SQLAlchemyLineageChain()
    first = chain.append(tenant_id=tenant_a, dataset_id="dataset-1", action="ingest",
                         source_ref="sha256:" + "a"*64, actor_id="operator-a")
    second = chain.append(tenant_id=tenant_a, dataset_id="dataset-1", action="classify",
                          source_ref="sha256:" + "b"*64, actor_id="operator-b")
    chain.append(tenant_id=tenant_b, dataset_id="dataset-2", action="ingest",
                 source_ref="sha256:" + "c"*64, actor_id="operator-c")

    assert first.previous_hash == "0" * 64
    assert second.previous_hash == first.event_hash
    assert chain.verify(tenant_a) is True
    assert chain.verify(tenant_b) is True
    assert len(chain.events(tenant_a)) == 2
    assert len(chain.events(tenant_a, "dataset-1")) == 2
    assert chain.events(tenant_b)[0].tenant_id == tenant_b

    with db_session(tenant_b) as db:
        assert db.execute(text(
            "SELECT count(*) FROM data_lineage_events WHERE tenant_id=:tenant"
        ), {"tenant": tenant_a}).scalar_one() == 0

    with pytest.raises(ValueError):
        chain.append(tenant_id=tenant_a, dataset_id="dataset-1", action="",
                     source_ref="opaque", actor_id="operator")



def test_quarantine_retention_recovers_after_object_delete_before_metadata_commit(monkeypatch):
    """A crash after deleting object bytes must leave a retryable pending row."""
    from uuid import uuid4
    import app.core.quarantine_retention as retention

    evidence_id = str(uuid4())
    storage_key = evidence_id + ".sqa"

    class InterruptibleStore:
        def __init__(self):
            self.objects = {("rls-a", storage_key): True}

        def ensure_ready(self):
            return None

        def exists(self, tenant_id, key):
            return self.objects.get((tenant_id, key), False)

        def delete(self, tenant_id, key):
            self.objects[(tenant_id, key)] = False

    store = InterruptibleStore()
    with db_session("rls-a") as db:
        db.execute(text("""INSERT INTO document_quarantine_evidence
          (id,tenant_id,sha256,size_bytes,original_filename,media_type,reason,storage_key,expires_at)
          VALUES (:id,'rls-a',:hash,20,'retry.pdf','application/pdf','clamav_detected',
                  :key,now()-interval '1 day')"""),
          {"id": evidence_id, "hash": "d" * 64, "key": storage_key})

    original_audit_event = retention.audit_event
    interrupted = {"done": False}

    def fail_after_object_delete(action, *args, **kwargs):
        if action == "documents.quarantine.purged" and not interrupted["done"]:
            interrupted["done"] = True
            raise RuntimeError("simulated process interruption before metadata commit")
        return original_audit_event(action, *args, **kwargs)

    monkeypatch.setattr(retention, "audit_event", fail_after_object_delete)

    with pytest.raises(RuntimeError, match="simulated process interruption"):
        retention.purge_expired_once(store=store)

    assert store.exists("rls-a", storage_key) is False
    with db_session("rls-a") as db:
        pending = db.execute(text("""SELECT purge_state FROM document_quarantine_evidence
          WHERE id=:id"""), {"id": evidence_id}).scalar_one()
        assert pending == "pending"

    # The next pass observes the missing object, audits it, and completes metadata cleanup.
    result = retention.purge_expired_once(store=store)
    assert result["deleted"] == 1
    assert result["missing_files"] == 1
    with db_session("rls-a") as db:
        assert db.execute(text("""SELECT count(*) FROM document_quarantine_evidence
          WHERE id=:id"""), {"id": evidence_id}).scalar_one() == 0
        assert db.execute(text("""SELECT count(*) FROM audit_events
          WHERE tenant_id='rls-a' AND action='documents.quarantine.purged'
            AND details->>'evidence_id'=:id"""), {"id": evidence_id}).scalar_one() == 1


def test_durable_multi_bank_portfolio_rows_are_tenant_isolated():
    with engine.begin() as connection:
        connection.execute(text("""
          INSERT INTO tenants(id,name)
          VALUES ('rls-multi-a','Synthetic Multi Bank A'),('rls-multi-b','Synthetic Multi Bank B')
          ON CONFLICT DO NOTHING
        """))
    marker = '{"data_classification":"SYNTHETIC_DEMO_ONLY"}'
    with db_session("rls-multi-a") as db:
        db.execute(text("""
          INSERT INTO demo_portfolio_customers
            (id,tenant_id,global_customer_id,local_customer_ref,customer_type,metadata)
          VALUES ('portfolio-customer-a','rls-multi-a','GLOBAL-CUST-00001',
                  'BANK-A-CUST-00001','retail',CAST(:metadata AS jsonb))
          ON CONFLICT DO NOTHING
        """), {"metadata": marker})
        db.execute(text("""
          INSERT INTO demo_portfolio_accounts
            (id,tenant_id,customer_id,local_account_ref,currency,metadata)
          VALUES ('portfolio-account-a','rls-multi-a','portfolio-customer-a',
                  'BANK-A-ACC-00001','BDT',CAST(:metadata AS jsonb))
          ON CONFLICT DO NOTHING
        """), {"metadata": marker})
        db.execute(text("""
          INSERT INTO demo_portfolio_loans
            (id,tenant_id,loan_ref,customer_id,amount_bdt,product,status,decision_policy,metadata)
          VALUES ('portfolio-loan-a','rls-multi-a','SYN-LOAN-A','portfolio-customer-a',
                  1000,'agriculture','under_review','HUMAN_REVIEW_REQUIRED',CAST(:metadata AS jsonb))
          ON CONFLICT DO NOTHING
        """), {"metadata": marker})
        db.execute(text("""
          INSERT INTO demo_portfolio_letters_of_credit
            (id,tenant_id,lc_ref,customer_id,amount_bdt,status,issuance_enabled,metadata)
          VALUES ('portfolio-lc-a','rls-multi-a','SYN-LC-A','portfolio-customer-a',
                  2000,'draft',false,CAST(:metadata AS jsonb))
          ON CONFLICT DO NOTHING
        """), {"metadata": marker})
    with db_session("rls-multi-b") as db:
        for table in ("demo_portfolio_customers", "demo_portfolio_accounts",
                      "demo_portfolio_loans", "demo_portfolio_letters_of_credit"):
            assert db.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
        with pytest.raises(Exception):
            db.execute(text("""
              INSERT INTO demo_portfolio_accounts
                (id,tenant_id,customer_id,local_account_ref,currency,metadata)
              VALUES ('portfolio-account-cross','rls-multi-b','portfolio-customer-a',
                      'BANK-B-ACC-00001','BDT',CAST(:metadata AS jsonb))
            """), {"metadata": marker})


def test_shared_banker_nonce_store_is_durable_tenant_scoped_and_expires():
    from app.services.banker_nonce_store import consume_nonce
    from sqlalchemy import text
    from datetime import datetime, timezone

    nonce = "c" * 32
    now = int(datetime.now(timezone.utc).timestamp())
    assert consume_nonce("rls-a", nonce, now) is True
    # A second API worker/process using the same database sees the replay.
    assert consume_nonce("rls-a", nonce, now) is False
    # Nonces are scoped to the bank tenant, not globally shared.
    assert consume_nonce("rls-b", nonce, now) is True
    # Expired entries are cleaned atomically before capacity checks.
    assert consume_nonce("rls-a", nonce, now + 61) is True
    with db_session("rls-a") as db:
        assert db.execute(text("""
          SELECT count(*) FROM banker_api_nonces
          WHERE tenant_id='rls-a' AND nonce_sha256=:digest
        """), {"digest": __import__("hashlib").sha256(nonce.encode()).hexdigest()}).scalar_one() == 1
    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM banker_api_nonces")).scalar_one() == 1



def test_synthetic_banker_transaction_ingestion_persists_idempotently_and_isolates_tenants():
    from copy import deepcopy
    from decimal import Decimal
    from app.services.banker_transaction_ingestion import ingest_synthetic_transactions

    bank_id = "bank-06"
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO tenants(id,name)
            VALUES (:id,'Synthetic Banker Ingestion Test')
            ON CONFLICT (id) DO NOTHING
        """), {"id": bank_id})

    payload = {
        "bank_id": bank_id,
        "data_classification": "SYNTHETIC_DEMO_ONLY",
        "items": [{
            "event_id": "bank-06-SYN-TXN-90001",
            "account_ref": "BANK-06-SYN-ACC-0001",
            "amount": "1250.50",
            "currency": "BDT",
            "direction": "credit",
        }],
    }

    first = ingest_synthetic_transactions(bank_id, payload)
    replay = ingest_synthetic_transactions(bank_id, payload)
    assert first == {"received": 1, "inserted": 1, "duplicates": 0}
    assert replay == {"received": 1, "inserted": 0, "duplicates": 1}

    changed = deepcopy(payload)
    changed["items"][0]["amount"] = "1250.51"
    with pytest.raises(ValueError, match="reused with a different payload"):
        ingest_synthetic_transactions(bank_id, changed)

    with db_session(bank_id) as db:
        row = db.execute(text("""
            SELECT amount,status,metadata->>'data_classification' AS classification
            FROM banker_ingested_transactions
            WHERE source_event_id='bank-06-SYN-TXN-90001'
        """)).one()
        assert row.amount == Decimal("1250.50")
        assert row.status == "RECEIVED_REVIEW_REQUIRED"
        assert row.classification == "SYNTHETIC_DEMO_ONLY"

    with db_session("rls-a") as db:
        assert db.execute(text("""
            SELECT count(*) FROM banker_ingested_transactions
            WHERE tenant_id=:tenant
        """), {"tenant": bank_id}).scalar_one() == 0



def test_synthetic_statement_ingestion_is_durable_idempotent_and_tenant_scoped():
    from copy import deepcopy
    from app.services.banker_statement_ingestion import ingest_synthetic_statement

    bank_id = "bank-07"
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO tenants(id,name)
            VALUES (:id,'Synthetic Statement Ingestion Test')
            ON CONFLICT (id) DO NOTHING
        """), {"id": bank_id})

    payload = {
        "bank_id": bank_id,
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

    first = ingest_synthetic_statement(bank_id, payload)
    replay = ingest_synthetic_statement(bank_id, payload)
    assert first["inserted"] is True
    assert first["transaction_count"] == 1
    assert replay == {"status": "duplicate", "inserted": False,
                      "statement_id": "bank-07-SYN-STMT-90001"}

    changed = deepcopy(payload)
    changed["closing_balance"] = "11251.00"
    with pytest.raises(ValueError, match="reused with a different payload"):
        ingest_synthetic_statement(bank_id, changed)

    with db_session(bank_id) as db:
        row = db.execute(text("""
            SELECT status,transaction_count,payload->>'data_classification' AS classification
            FROM banker_ingested_statements
            WHERE source_statement_id='bank-07-SYN-STMT-90001'
        """)).one()
        assert row.status == "RECEIVED_REVIEW_REQUIRED"
        assert row.transaction_count == 1
        assert row.classification == "SYNTHETIC_DEMO_ONLY"

    with db_session("rls-a") as db:
        assert db.execute(text("""
            SELECT count(*) FROM banker_ingested_statements
            WHERE tenant_id=:tenant
        """), {"tenant": bank_id}).scalar_one() == 0


def test_custom_rbac_roles_and_permission_mappings_are_tenant_isolated():
    """Tenant-specific role names and their ACL mappings must not cross RLS boundaries."""
    with engine.begin() as connection:
        connection.execute(text("""
            INSERT INTO tenants(id,name)
            VALUES ('rbac-tenant-a','RBAC Tenant A'),('rbac-tenant-b','RBAC Tenant B')
            ON CONFLICT (id) DO NOTHING
        """))

    # Role catalog writes are deliberately reserved for the schema/admin connection.
    admin_engine = create_engine(settings.migration_database_url, pool_pre_ping=True)
    try:
        with admin_engine.begin() as connection:
            connection.execute(text("""
                INSERT INTO roles(id,tenant_id,role_key,name,is_system)
                VALUES
                  ('redteam-role-a','rbac-tenant-a','redteam_custom','Tenant A Custom',false),
                  ('redteam-role-b','rbac-tenant-b','redteam_custom','Tenant B Custom',false)
                ON CONFLICT (id) DO NOTHING
            """))
            connection.execute(text("""
                INSERT INTO role_permissions(role_id,permission_id)
                VALUES ('redteam-role-a','perm_ai_chat'),
                       ('redteam-role-b','perm_ai_chat')
                ON CONFLICT DO NOTHING
            """))
    finally:
        admin_engine.dispose()

    with db_session("rbac-tenant-a") as db:
        visible_roles = set(db.execute(text("""
            SELECT id FROM roles
            WHERE id IN ('redteam-role-a','redteam-role-b')
        """)).scalars().all())
        visible_mappings = set(db.execute(text("""
            SELECT role_id FROM role_permissions
            WHERE role_id IN ('redteam-role-a','redteam-role-b')
        """)).scalars().all())
        assert visible_roles == {"redteam-role-a"}
        assert visible_mappings == {"redteam-role-a"}
        # Shared system roles remain available for permission resolution.
        assert db.execute(text("""
            SELECT count(*) FROM roles
            WHERE tenant_id IS NULL AND role_key='platform_admin'
        """)).scalar_one() == 1

    with db_session("rbac-tenant-b") as db:
        visible_roles = set(db.execute(text("""
            SELECT id FROM roles
            WHERE id IN ('redteam-role-a','redteam-role-b')
        """)).scalars().all())
        visible_mappings = set(db.execute(text("""
            SELECT role_id FROM role_permissions
            WHERE role_id IN ('redteam-role-a','redteam-role-b')
        """)).scalars().all())
        assert visible_roles == {"redteam-role-b"}
        assert visible_mappings == {"redteam-role-b"}


def test_tenant_runtime_cannot_mutate_shared_rbac_catalog():
    """Shared system roles and their ACL mappings are readable, never tenant-writable."""
    with pytest.raises(DBAPIError):
        with db_session("rbac-tenant-a") as db:
            db.execute(text("""
                INSERT INTO roles(id,tenant_id,role_key,name,is_system)
                VALUES (
                    'redteam-global-write-probe',
                    NULL,
                    'redteam_global_write_probe',
                    'Must be rejected',
                    false
                )
            """))

    with pytest.raises(DBAPIError):
        with db_session("rbac-tenant-a") as db:
            db.execute(text("""
                INSERT INTO role_permissions(role_id,permission_id)
                SELECT id, 'perm_ai_chat'
                FROM roles
                WHERE tenant_id IS NULL AND role_key='platform_admin'
            """))

    # Runtime role has no UPDATE grant on the shared RBAC catalog. The
    # database must reject the write itself (not merely hide the target row
    # through RLS and return rowcount=0).
    with pytest.raises(DBAPIError):
        with db_session("rbac-tenant-a") as db:
            db.execute(text("""
                UPDATE roles
                SET name='Tenant tamper attempt'
                WHERE tenant_id IS NULL AND role_key='platform_admin'
            """))

    # Verify through the migration/admin connection that the shared role
    # remained unchanged after the denied runtime write.
    admin_engine = create_engine(settings.migration_database_url, pool_pre_ping=True)
    try:
        with admin_engine.connect() as connection:
            role_name = connection.execute(text("""
                SELECT name FROM roles
                WHERE tenant_id IS NULL AND role_key='platform_admin'
            """)).scalar_one()
        assert role_name != "Tenant tamper attempt"
    finally:
        admin_engine.dispose()


def test_data_import_jobs_are_tenant_scoped_and_insertable():
    from uuid import uuid4

    job_id = str(uuid4())
    with db_session("rls-a") as db:
        db.execute(text("""
          INSERT INTO users(id,email,password_hash,role,tenant_id)
          VALUES ('user-a','a@rls.test','x','employee','rls-a')
          ON CONFLICT (id) DO NOTHING
        """))
        db.execute(text("""
          INSERT INTO data_import_jobs
            (id,tenant_id,data_type,source_name,source_format,status,
             rows_total,rows_created,rows_skipped,error_summary,created_by)
          VALUES (:id,'rls-a','accounts','tenant-a.csv','csv','completed',
                  1,1,0,'[]'::jsonb,'user-a')
        """), {"id": job_id})
        assert db.execute(text("SELECT count(*) FROM data_import_jobs WHERE id=:id"),
                          {"id": job_id}).scalar_one() == 1

    with db_session("rls-b") as db:
        assert db.execute(text("SELECT count(*) FROM data_import_jobs WHERE id=:id"),
                          {"id": job_id}).scalar_one() == 0
        assert db.execute(text("SELECT count(*) FROM data_import_jobs WHERE tenant_id='rls-a'")).scalar_one() == 0

    with db_session() as db:
        assert db.execute(text("SELECT count(*) FROM data_import_jobs WHERE id=:id"),
                          {"id": job_id}).scalar_one() == 0

    with db_session("rls-a") as db:
        assert db.execute(text("SELECT count(*) FROM data_import_jobs WHERE id=:id"),
                          {"id": job_id}).scalar_one() == 1
