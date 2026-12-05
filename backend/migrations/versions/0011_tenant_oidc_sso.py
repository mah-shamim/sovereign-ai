"""Tenant-isolated OIDC providers and one-time login transactions."""
from alembic import op
revision = "0011_tenant_oidc_sso"
down_revision = "0010_email_outbox"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""
    CREATE TABLE tenant_oidc_providers (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL UNIQUE REFERENCES tenants(id) ON DELETE CASCADE,
      issuer TEXT NOT NULL, client_id VARCHAR(300) NOT NULL, client_secret_enc TEXT NOT NULL,
      enabled BOOLEAN NOT NULL DEFAULT FALSE, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    ALTER TABLE tenant_oidc_providers ENABLE ROW LEVEL SECURITY;
    ALTER TABLE tenant_oidc_providers FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON tenant_oidc_providers
      USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON tenant_oidc_providers TO sovereign_app;

    CREATE TABLE oidc_login_transactions (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      provider_id VARCHAR(64) NOT NULL REFERENCES tenant_oidc_providers(id) ON DELETE CASCADE,
      state_hash CHAR(64) NOT NULL UNIQUE, nonce VARCHAR(128) NOT NULL, verifier_enc TEXT NOT NULL,
      expires_at TIMESTAMPTZ NOT NULL, used_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_oidc_login_transactions_expiry ON oidc_login_transactions(tenant_id,expires_at) WHERE used_at IS NULL;
    ALTER TABLE oidc_login_transactions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE oidc_login_transactions FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON oidc_login_transactions
      USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON oidc_login_transactions TO sovereign_app;
    """)

def downgrade():
    op.execute("DROP TABLE IF EXISTS oidc_login_transactions; DROP TABLE IF EXISTS tenant_oidc_providers;")
