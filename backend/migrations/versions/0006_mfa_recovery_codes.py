"""P0: one-time MFA recovery codes."""
from alembic import op

revision = "0006_mfa_recovery_codes"
down_revision = "0005_auth_throttling"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""
    CREATE TABLE mfa_recovery_codes (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      code_hash CHAR(64) NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      used_at TIMESTAMPTZ,
      UNIQUE(user_id,code_hash)
    );
    CREATE INDEX ix_mfa_recovery_user_unused ON mfa_recovery_codes(tenant_id,user_id) WHERE used_at IS NULL;
    ALTER TABLE mfa_recovery_codes ENABLE ROW LEVEL SECURITY;
    ALTER TABLE mfa_recovery_codes FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON mfa_recovery_codes
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON mfa_recovery_codes TO sovereign_app;
    """)

def downgrade():
    op.execute("DROP TABLE IF EXISTS mfa_recovery_codes")
