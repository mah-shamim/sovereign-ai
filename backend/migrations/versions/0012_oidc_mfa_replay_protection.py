"""One-time OIDC MFA challenges and TOTP replay protection."""
from alembic import op

revision = "0012_oidc_mfa_replay_protection"
down_revision = "0011_tenant_oidc_sso"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    ALTER TABLE users ADD COLUMN mfa_last_totp_counter BIGINT;

    CREATE TABLE oidc_mfa_challenges (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
      user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      challenge_hash CHAR(64) NOT NULL UNIQUE,
      attempts SMALLINT NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 5),
      expires_at TIMESTAMPTZ NOT NULL,
      used_at TIMESTAMPTZ,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_oidc_mfa_challenges_expiry
      ON oidc_mfa_challenges(tenant_id, expires_at) WHERE used_at IS NULL;
    ALTER TABLE oidc_mfa_challenges ENABLE ROW LEVEL SECURITY;
    ALTER TABLE oidc_mfa_challenges FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON oidc_mfa_challenges
      USING (tenant_id=NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id=NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON oidc_mfa_challenges TO sovereign_app;
    """)


def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS oidc_mfa_challenges;
    ALTER TABLE users DROP COLUMN IF EXISTS mfa_last_totp_counter;
    """)
