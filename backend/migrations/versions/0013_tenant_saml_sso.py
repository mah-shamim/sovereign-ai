"""Tenant-isolated SAML 2.0 providers, login requests and assertion replay ledger."""
from alembic import op

revision = "0013_tenant_saml_sso"
down_revision = "0012_oidc_mfa_replay_protection"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE tenant_saml_providers (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL UNIQUE REFERENCES tenants(id) ON DELETE CASCADE,
      idp_metadata_enc TEXT NOT NULL,
      email_attribute VARCHAR(255) NOT NULL DEFAULT 'email',
      enabled BOOLEAN NOT NULL DEFAULT FALSE,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    ALTER TABLE tenant_saml_providers ENABLE ROW LEVEL SECURITY;
    ALTER TABLE tenant_saml_providers FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON tenant_saml_providers
      USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON tenant_saml_providers TO sovereign_app;

    CREATE TABLE saml_login_transactions (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      request_id VARCHAR(255) NOT NULL UNIQUE,
      relay_state_hash CHAR(64) NOT NULL UNIQUE,
      expires_at TIMESTAMPTZ NOT NULL,
      used_at TIMESTAMPTZ,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_saml_login_transactions_expiry
      ON saml_login_transactions(tenant_id,expires_at) WHERE used_at IS NULL;
    ALTER TABLE saml_login_transactions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE saml_login_transactions FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON saml_login_transactions
      USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON saml_login_transactions TO sovereign_app;

    CREATE TABLE saml_assertion_replays (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      assertion_id_hash CHAR(64) NOT NULL,
      expires_at TIMESTAMPTZ NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(tenant_id,assertion_id_hash)
    );
    CREATE INDEX ix_saml_assertion_replays_expiry
      ON saml_assertion_replays(tenant_id,expires_at);
    ALTER TABLE saml_assertion_replays ENABLE ROW LEVEL SECURITY;
    ALTER TABLE saml_assertion_replays FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON saml_assertion_replays
      USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON saml_assertion_replays TO sovereign_app;
    """)


def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS saml_assertion_replays;
    DROP TABLE IF EXISTS saml_login_transactions;
    DROP TABLE IF EXISTS tenant_saml_providers;
    """)
