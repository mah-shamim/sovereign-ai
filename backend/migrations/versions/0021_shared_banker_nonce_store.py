"""Shared durable replay protection for synthetic Banker API requests."""
from alembic import op

revision = "0021_shared_banker_nonce_store"
down_revision = "0020_durable_multibank_portfolio"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE banker_api_nonces (
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      nonce_sha256 CHAR(64) NOT NULL,
      expires_at TIMESTAMPTZ NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, nonce_sha256),
      CHECK (nonce_sha256 ~ '^[0-9a-f]{64}$')
    );
    CREATE INDEX ix_banker_api_nonces_expiry ON banker_api_nonces(expires_at);
    ALTER TABLE banker_api_nonces ENABLE ROW LEVEL SECURITY;
    ALTER TABLE banker_api_nonces FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON banker_api_nonces
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT, INSERT, DELETE ON banker_api_nonces TO sovereign_app;
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS banker_api_nonces")
