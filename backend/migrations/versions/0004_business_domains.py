"""P2/P3 domain foundations: banking, compliance, support, risk and fraud cases."""
from alembic import op

revision = "0004_business_domains"
down_revision = "0003_p1_async_acl"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""
    CREATE TABLE banking_accounts (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      external_ref VARCHAR(120) NOT NULL, account_type VARCHAR(40) NOT NULL,
      currency CHAR(3) NOT NULL, status VARCHAR(24) NOT NULL DEFAULT 'active'
        CHECK (status IN ('active','frozen','closed','pending_review')),
      metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_by VARCHAR(64) NOT NULL REFERENCES users(id),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id,external_ref), UNIQUE(id,tenant_id)
    );
    CREATE TABLE banking_transactions (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      account_id VARCHAR(64) NOT NULL,
      external_ref VARCHAR(120) NOT NULL, amount NUMERIC(20,4) NOT NULL CHECK(amount > 0),
      currency CHAR(3) NOT NULL, direction VARCHAR(8) NOT NULL CHECK(direction IN ('debit','credit')),
      occurred_at TIMESTAMPTZ NOT NULL, channel VARCHAR(40) NOT NULL,
      counterparty_ref VARCHAR(120), metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_by VARCHAR(64) NOT NULL REFERENCES users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id,external_ref),
      CONSTRAINT fk_banking_tx_account_tenant FOREIGN KEY(account_id,tenant_id) REFERENCES banking_accounts(id,tenant_id)
    );
    CREATE INDEX ix_banking_tx_account_time ON banking_transactions(tenant_id,account_id,occurred_at DESC);
    CREATE TABLE compliance_cases (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      case_type VARCHAR(40) NOT NULL CHECK(case_type IN ('kyc','aml','sanctions','pep','regulatory')),
      subject_ref VARCHAR(120) NOT NULL, severity VARCHAR(16) NOT NULL DEFAULT 'medium'
        CHECK(severity IN ('low','medium','high','critical')),
      status VARCHAR(24) NOT NULL DEFAULT 'open'
        CHECK(status IN ('open','investigating','escalated','closed','dismissed')),
      summary TEXT NOT NULL, evidence JSONB NOT NULL DEFAULT '[]'::jsonb,
      assigned_to VARCHAR(64) REFERENCES users(id), created_by VARCHAR(64) NOT NULL REFERENCES users(id),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_compliance_cases_queue ON compliance_cases(tenant_id,status,severity,created_at DESC);
    CREATE TABLE support_tickets (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      customer_ref VARCHAR(120) NOT NULL, channel VARCHAR(24) NOT NULL
        CHECK(channel IN ('web','email','phone','branch','whatsapp','api')),
      subject VARCHAR(240) NOT NULL, description TEXT NOT NULL,
      priority VARCHAR(12) NOT NULL DEFAULT 'normal' CHECK(priority IN ('low','normal','high','urgent')),
      status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK(status IN ('open','assigned','pending_customer','resolved','closed')),
      assigned_to VARCHAR(64) REFERENCES users(id), created_by VARCHAR(64) NOT NULL REFERENCES users(id),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_support_ticket_queue ON support_tickets(tenant_id,status,priority,created_at DESC);
    CREATE TABLE risk_assessments (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      subject_type VARCHAR(32) NOT NULL CHECK(subject_type IN ('customer','account','transaction','portfolio','institution')),
      subject_ref VARCHAR(120) NOT NULL, risk_domain VARCHAR(32) NOT NULL
        CHECK(risk_domain IN ('credit','operational','liquidity','market','transactional')),
      score NUMERIC(6,2) NOT NULL CHECK(score >= 0 AND score <= 100),
      rating VARCHAR(16) NOT NULL CHECK(rating IN ('low','medium','high','critical','unrated')),
      reasons JSONB NOT NULL DEFAULT '[]'::jsonb, model_version VARCHAR(120) NOT NULL,
      validation_status VARCHAR(24) NOT NULL DEFAULT 'unvalidated'
        CHECK(validation_status IN ('unvalidated','validated','suspended')),
      human_decision VARCHAR(24) NOT NULL DEFAULT 'pending'
        CHECK(human_decision IN ('pending','accepted','overridden','rejected')),
      reviewer_id VARCHAR(64) REFERENCES users(id), reviewer_note TEXT,
      created_by VARCHAR(64) NOT NULL REFERENCES users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_risk_assessments_subject ON risk_assessments(tenant_id,subject_type,subject_ref,created_at DESC);
    CREATE TABLE fraud_cases (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      transaction_ref VARCHAR(120) NOT NULL, risk_score NUMERIC(6,2) NOT NULL CHECK(risk_score BETWEEN 0 AND 100),
      reasons JSONB NOT NULL DEFAULT '[]'::jsonb,
      status VARCHAR(20) NOT NULL DEFAULT 'open' CHECK(status IN ('open','investigating','escalated','confirmed','false_positive','closed')),
      disposition_note TEXT, assigned_to VARCHAR(64) REFERENCES users(id),
      created_by VARCHAR(64) NOT NULL REFERENCES users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_fraud_cases_queue ON fraud_cases(tenant_id,status,created_at DESC);
    DO $$
    DECLARE t TEXT;
    BEGIN
      FOREACH t IN ARRAY ARRAY['banking_accounts','banking_transactions','compliance_cases','support_tickets','risk_assessments','fraud_cases'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')) WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),''''))', t);
      END LOOP;
    END $$;
    INSERT INTO permissions(id,permission_key,description) VALUES
      ('perm_banking_read','banking.read','Read institutional accounts and transactions'),
      ('perm_banking_write','banking.write','Create banking account and transaction records'),
      ('perm_compliance_read','compliance.read','Read compliance cases'),
      ('perm_compliance_write','compliance.write','Create and update compliance cases'),
      ('perm_support_read','support.read','Read customer support tickets'),
      ('perm_support_write','support.write','Create and update customer support tickets'),
      ('perm_risk_read','risk.read','Read risk assessments'),
      ('perm_risk_write','risk.write','Create risk assessments for human review'),
      ('perm_risk_review','risk.review','Record human risk assessment decisions'),
      ('perm_fraud_cases_read','fraud.cases.read','Read fraud investigation cases'),
      ('perm_fraud_cases_write','fraud.cases.write','Create and update fraud investigation cases')
    ON CONFLICT(permission_key) DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key IN ('platform_admin','institution_admin')
        AND p.permission_key IN ('banking.read','banking.write','compliance.read','compliance.write',
          'support.read','support.write','risk.read','risk.write','risk.review','fraud.cases.read','fraud.cases.write')
      ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key='compliance_officer' AND p.permission_key IN ('compliance.read','compliance.write')
      ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key='risk_analyst' AND p.permission_key IN ('risk.read','risk.write','risk.review','banking.read','fraud.cases.read')
      ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key='fraud_analyst' AND p.permission_key IN ('fraud.cases.read','fraud.cases.write','banking.read')
      ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key='employee' AND p.permission_key IN ('support.read','support.write')
      ON CONFLICT DO NOTHING;
    GRANT SELECT,INSERT,UPDATE,DELETE ON banking_accounts,banking_transactions,compliance_cases,support_tickets,risk_assessments,fraud_cases TO sovereign_app;
    """)
    
def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS fraud_cases;
    DROP TABLE IF EXISTS risk_assessments;
    DROP TABLE IF EXISTS support_tickets;
    DROP TABLE IF EXISTS compliance_cases;
    DROP TABLE IF EXISTS banking_transactions;
    DROP TABLE IF EXISTS banking_accounts;
    DELETE FROM permissions WHERE permission_key IN ('banking.read','banking.write','compliance.read','compliance.write',
      'support.read','support.write','risk.read','risk.write','risk.review','fraud.cases.read','fraud.cases.write');
    """)
