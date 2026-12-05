"""P0: one-time password recovery tokens and shared throttling."""
from alembic import op

revision = "0009_password_recovery"
down_revision = "0008_quarantine_legal_hold"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE password_reset_tokens (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      token_hash CHAR(64) NOT NULL UNIQUE,
      expires_at TIMESTAMPTZ NOT NULL,
      used_at TIMESTAMPTZ,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_password_reset_tokens_user_active
      ON password_reset_tokens(tenant_id,user_id,expires_at)
      WHERE used_at IS NULL;

    ALTER TABLE password_reset_tokens ENABLE ROW LEVEL SECURITY;
    ALTER TABLE password_reset_tokens FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON password_reset_tokens
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),'')
             OR current_setting('app.auth_lookup',true) = 'true')
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON password_reset_tokens TO sovereign_app;

    CREATE TABLE password_reset_attempts (
      key_hash CHAR(64) PRIMARY KEY,
      attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
      window_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      locked_until TIMESTAMPTZ,
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_password_reset_attempts_locked_until
      ON password_reset_attempts(locked_until);
    CREATE INDEX ix_password_reset_attempts_updated_at
      ON password_reset_attempts(updated_at);
    GRANT SELECT,INSERT,UPDATE,DELETE ON password_reset_attempts TO sovereign_app;
    """)


def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS password_reset_tokens;
    DROP TABLE IF EXISTS password_reset_attempts;
    """)
