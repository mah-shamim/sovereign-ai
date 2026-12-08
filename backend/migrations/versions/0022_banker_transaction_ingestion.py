"""Durable tenant-isolated inbox for read-only synthetic bank transaction events."""
from alembic import op

revision = "0022_banker_transaction_ingestion"
down_revision = "0021_shared_banker_nonce_store"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE banker_ingested_transactions (
      id VARCHAR(180) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      bank_id VARCHAR(64) NOT NULL,
      source_event_id VARCHAR(120) NOT NULL,
      account_ref VARCHAR(128) NOT NULL,
      amount NUMERIC(20,2) NOT NULL CHECK(amount > 0),
      currency CHAR(3) NOT NULL CHECK(currency = 'BDT'),
      direction VARCHAR(8) NOT NULL CHECK(direction IN ('credit','debit')),
      source_payload_sha256 CHAR(64) NOT NULL CHECK(source_payload_sha256 ~ '^[0-9a-f]{64}$'),
      status VARCHAR(40) NOT NULL DEFAULT 'RECEIVED_REVIEW_REQUIRED'
        CHECK(status = 'RECEIVED_REVIEW_REQUIRED'),
      metadata JSONB NOT NULL,
      received_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id, source_event_id),
      CHECK(bank_id = tenant_id),
      CHECK(account_ref ~ ('^' || upper(bank_id) || '-SYN-ACC-[0-9]{4}
      CHECK(COALESCE(metadata->>'data_classification','') = 'SYNTHETIC_DEMO_ONLY')
    );
    CREATE INDEX ix_banker_ingested_transactions_review
      ON banker_ingested_transactions(tenant_id, received_at DESC);
    ALTER TABLE banker_ingested_transactions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE banker_ingested_transactions FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON banker_ingested_transactions
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT, INSERT ON banker_ingested_transactions TO sovereign_app;
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS banker_ingested_transactions")
)),
      CHECK(COALESCE(metadata->>'data_classification','') = 'SYNTHETIC_DEMO_ONLY')
    );
    CREATE INDEX ix_banker_ingested_transactions_review
      ON banker_ingested_transactions(tenant_id, received_at DESC);
    ALTER TABLE banker_ingested_transactions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE banker_ingested_transactions FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON banker_ingested_transactions
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT, INSERT ON banker_ingested_transactions TO sovereign_app;
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS banker_ingested_transactions")
