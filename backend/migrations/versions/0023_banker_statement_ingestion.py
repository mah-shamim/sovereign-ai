"""Durable tenant-isolated inbox for synthetic bank statement snapshots."""
from alembic import op

revision = "0023_banker_stmt_ingest"
down_revision = "0022_banker_txn_ingest"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE banker_ingested_statements (
      id VARCHAR(180) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      bank_id VARCHAR(64) NOT NULL,
      source_statement_id VARCHAR(120) NOT NULL,
      account_ref VARCHAR(128) NOT NULL,
      statement_date DATE NOT NULL,
      currency CHAR(3) NOT NULL CHECK(currency = 'BDT'),
      opening_balance NUMERIC(20,2) NOT NULL CHECK(opening_balance >= 0),
      closing_balance NUMERIC(20,2) NOT NULL CHECK(closing_balance >= 0),
      transaction_count INTEGER NOT NULL CHECK(transaction_count BETWEEN 0 AND 500),
      source_payload_sha256 CHAR(64) NOT NULL CHECK(source_payload_sha256 ~ '^[0-9a-f]{64}$'),
      status VARCHAR(40) NOT NULL DEFAULT 'RECEIVED_REVIEW_REQUIRED'
        CHECK(status = 'RECEIVED_REVIEW_REQUIRED'),
      payload JSONB NOT NULL,
      metadata JSONB NOT NULL,
      received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id, source_statement_id),
      CHECK(bank_id = tenant_id),
      CHECK(source_statement_id ~ ('^' || bank_id || '-SYN-STMT-[0-9]{5}$')),
      CHECK(account_ref ~ ('^' || upper(bank_id) || '-SYN-ACC-[0-9]{4}$')),
      CHECK(COALESCE(metadata->>'data_classification','') = 'SYNTHETIC_DEMO_ONLY'),
      CHECK(COALESCE(payload->>'data_classification','') = 'SYNTHETIC_DEMO_ONLY')
    );
    CREATE INDEX ix_banker_ingested_statements_review
      ON banker_ingested_statements(tenant_id, received_at DESC);
    ALTER TABLE banker_ingested_statements ENABLE ROW LEVEL SECURITY;
    ALTER TABLE banker_ingested_statements FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON banker_ingested_statements
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT, INSERT ON banker_ingested_statements TO sovereign_app;
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS banker_ingested_statements")
