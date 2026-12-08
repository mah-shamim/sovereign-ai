"""Durable tenant-isolated storage for the ten-bank synthetic portfolio."""
from alembic import op

revision = "0020_durable_multibank_portfolio"
down_revision = "0019_durable_data_lineage"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE demo_portfolio_customers (
      id VARCHAR(96) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      global_customer_id VARCHAR(64) NOT NULL,
      local_customer_ref VARCHAR(96) NOT NULL,
      customer_type VARCHAR(24) NOT NULL CHECK(customer_type IN ('retail','sme','corporate')),
      metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id, local_customer_ref),
      UNIQUE(tenant_id, id),
      CHECK(COALESCE(metadata->>'data_classification','') = 'SYNTHETIC_DEMO_ONLY')
    );
    CREATE INDEX ix_demo_portfolio_customer_global_lookup
      ON demo_portfolio_customers(tenant_id, global_customer_id);

    CREATE TABLE demo_portfolio_accounts (
      id VARCHAR(128) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      customer_id VARCHAR(96) NOT NULL,
      local_account_ref VARCHAR(128) NOT NULL,
      currency CHAR(3) NOT NULL DEFAULT 'BDT',
      metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id, local_account_ref),
      FOREIGN KEY(tenant_id, customer_id)
        REFERENCES demo_portfolio_customers(tenant_id, id) ON DELETE CASCADE,
      CHECK(COALESCE(metadata->>'data_classification','') = 'SYNTHETIC_DEMO_ONLY')
    );
    CREATE INDEX ix_demo_portfolio_accounts_customer
      ON demo_portfolio_accounts(tenant_id, customer_id);

    CREATE TABLE demo_portfolio_loans (
      id VARCHAR(128) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      loan_ref VARCHAR(96) NOT NULL,
      customer_id VARCHAR(96) NOT NULL,
      amount_bdt NUMERIC(20,2) NOT NULL CHECK(amount_bdt > 0),
      product VARCHAR(32) NOT NULL,
      status VARCHAR(32) NOT NULL CHECK(status IN ('submitted','under_review','approved_pending_human')),
      decision_policy VARCHAR(40) NOT NULL CHECK(decision_policy = 'HUMAN_REVIEW_REQUIRED'),
      metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id, loan_ref),
      FOREIGN KEY(tenant_id, customer_id)
        REFERENCES demo_portfolio_customers(tenant_id, id) ON DELETE CASCADE,
      CHECK(COALESCE(metadata->>'data_classification','') = 'SYNTHETIC_DEMO_ONLY')
    );
    CREATE INDEX ix_demo_portfolio_loans_queue
      ON demo_portfolio_loans(tenant_id, status, created_at DESC);

    CREATE TABLE demo_portfolio_letters_of_credit (
      id VARCHAR(128) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      lc_ref VARCHAR(96) NOT NULL,
      customer_id VARCHAR(96) NOT NULL,
      amount_bdt NUMERIC(20,2) NOT NULL CHECK(amount_bdt > 0),
      status VARCHAR(32) NOT NULL CHECK(status IN ('draft','under_review','documents_pending')),
      issuance_enabled BOOLEAN NOT NULL DEFAULT FALSE CHECK(issuance_enabled = FALSE),
      metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id, lc_ref),
      FOREIGN KEY(tenant_id, customer_id)
        REFERENCES demo_portfolio_customers(tenant_id, id) ON DELETE CASCADE,
      CHECK(COALESCE(metadata->>'data_classification','') = 'SYNTHETIC_DEMO_ONLY')
    );
    CREATE INDEX ix_demo_portfolio_lc_queue
      ON demo_portfolio_letters_of_credit(tenant_id, status, created_at DESC);

    DO $$
    DECLARE t TEXT;
    BEGIN
      FOREACH t IN ARRAY ARRAY[
        'demo_portfolio_customers','demo_portfolio_accounts',
        'demo_portfolio_loans','demo_portfolio_letters_of_credit'
      ] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
          'CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')) WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),''''))',
          t
        );
      END LOOP;
    END $$;
    GRANT SELECT, INSERT ON demo_portfolio_customers, demo_portfolio_accounts,
      demo_portfolio_loans, demo_portfolio_letters_of_credit TO sovereign_app;
    """)
    

def downgrade():
    op.execute("""
      DROP TABLE IF EXISTS demo_portfolio_letters_of_credit;
      DROP TABLE IF EXISTS demo_portfolio_loans;
      DROP TABLE IF EXISTS demo_portfolio_accounts;
      DROP TABLE IF EXISTS demo_portfolio_customers;
    """)
