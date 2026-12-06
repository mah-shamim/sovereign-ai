"""P2 banking products: lending, trade finance and investigation workbench."""
from alembic import op

revision = "0017_demo_lending_trade"
down_revision = "0016_global_sanctions_screening"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""
    CREATE TABLE loan_applications (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      application_ref VARCHAR(120) NOT NULL, customer_ref VARCHAR(120) NOT NULL,
      account_id VARCHAR(64), product_type VARCHAR(40) NOT NULL CHECK(product_type IN
        ('personal','home','auto',' SME','agriculture','working_capital','term_loan')),
      requested_amount NUMERIC(20,2) NOT NULL CHECK(requested_amount > 0),
      currency CHAR(3) NOT NULL, tenor_months INTEGER NOT NULL CHECK(tenor_months BETWEEN 1 AND 480),
      annual_rate NUMERIC(7,4) NOT NULL CHECK(annual_rate BETWEEN 0 AND 100),
      purpose TEXT NOT NULL, status VARCHAR(24) NOT NULL DEFAULT 'submitted'
        CHECK(status IN ('submitted','under_review','approved_pending_human','rejected','disbursed','closed')),
      risk_score NUMERIC(6,2) CHECK(risk_score BETWEEN 0 AND 100),
      metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_by VARCHAR(64) NOT NULL REFERENCES users(id),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id,application_ref),
      FOREIGN KEY(account_id,tenant_id) REFERENCES banking_accounts(id,tenant_id)
    );
    CREATE INDEX ix_loan_queue ON loan_applications(tenant_id,status,created_at DESC);

    CREATE TABLE letters_of_credit (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      lc_ref VARCHAR(120) NOT NULL, applicant_ref VARCHAR(120) NOT NULL,
      beneficiary_name VARCHAR(240) NOT NULL, issuing_account_id VARCHAR(64),
      amount NUMERIC(20,2) NOT NULL CHECK(amount > 0), currency CHAR(3) NOT NULL,
      lc_type VARCHAR(24) NOT NULL CHECK(lc_type IN ('sight','usance','transferable','standby')),
      issue_date DATE NOT NULL, expiry_date DATE NOT NULL, latest_shipment_date DATE,
      goods_description TEXT NOT NULL, status VARCHAR(24) NOT NULL DEFAULT 'draft'
        CHECK(status IN ('draft','under_review','issued_pending_human','issued','documents_received','discrepant','honoured','expired','cancelled')),
      country_of_origin CHAR(2), metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_by VARCHAR(64) NOT NULL REFERENCES users(id),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id,lc_ref),
      CHECK(expiry_date >= issue_date),
      FOREIGN KEY(issuing_account_id,tenant_id) REFERENCES banking_accounts(id,tenant_id)
    );
    CREATE INDEX ix_lc_queue ON letters_of_credit(tenant_id,status,expiry_date);

    CREATE TABLE investigations (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      investigation_ref VARCHAR(120) NOT NULL, investigation_type VARCHAR(32) NOT NULL
        CHECK(investigation_type IN ('aml','fraud','kyc','sanctions','trade_based_ml','internal')),
      subject_ref VARCHAR(120) NOT NULL, linked_case_id VARCHAR(64),
      priority VARCHAR(12) NOT NULL CHECK(priority IN ('low','normal','high','critical')),
      status VARCHAR(24) NOT NULL DEFAULT 'open'
        CHECK(status IN ('open','evidence_gathering','analysis','escalated','closed','substantiated','unsubstantiated')),
      findings JSONB NOT NULL DEFAULT '[]'::jsonb, actions JSONB NOT NULL DEFAULT '[]'::jsonb,
      assigned_to VARCHAR(64) REFERENCES users(id),
      created_by VARCHAR(64) NOT NULL REFERENCES users(id),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id,investigation_ref),
      FOREIGN KEY(linked_case_id) REFERENCES compliance_cases(id)
    );
    CREATE INDEX ix_investigation_queue ON investigations(tenant_id,status,priority,created_at DESC);

    DO $$
    DECLARE t TEXT;
    BEGIN
      FOREACH t IN ARRAY ARRAY['loan_applications','letters_of_credit','investigations'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format('CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')) WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),''''))', t);
      END LOOP;
    END $$;
    INSERT INTO permissions(id,permission_key,description) VALUES
      ('perm_lending_read','lending.read','Read loan applications'),
      ('perm_lending_write','lending.write','Create loan applications'),
      ('perm_trade_read','trade.read','Read letters of credit'),
      ('perm_trade_write','trade.write','Create letters of credit'),
      ('perm_investigation_read','investigation.read','Read investigations'),
      ('perm_investigation_write','investigation.write','Create and update investigations')
    ON CONFLICT(permission_key) DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key IN ('platform_admin','institution_admin')
        AND p.permission_key IN ('lending.read','lending.write','trade.read','trade.write','investigation.read','investigation.write')
      ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key='risk_analyst' AND p.permission_key IN ('lending.read','trade.read','investigation.read','investigation.write')
      ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key='compliance_officer' AND p.permission_key IN ('trade.read','investigation.read','investigation.write')
      ON CONFLICT DO NOTHING;
    GRANT SELECT,INSERT,UPDATE,DELETE ON loan_applications,letters_of_credit,investigations TO sovereign_app;
    """)

def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS investigations;
    DROP TABLE IF EXISTS letters_of_credit;
    DROP TABLE IF EXISTS loan_applications;
    DELETE FROM permissions WHERE permission_key IN
      ('lending.read','lending.write','trade.read','trade.write','investigation.read','investigation.write');
    """)
