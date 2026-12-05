"""P0: encrypted durable email outbox with retry state."""
from alembic import op

revision = "0010_email_outbox"
down_revision = "0009_password_recovery"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE email_outbox (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      reset_token_id VARCHAR(64) NOT NULL REFERENCES password_reset_tokens(id) ON DELETE CASCADE,
      payload_ciphertext BYTEA NOT NULL,
      expires_at TIMESTAMPTZ NOT NULL,
      status VARCHAR(16) NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','processing','sent','failed')),
      attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
      max_attempts INTEGER NOT NULL DEFAULT 8 CHECK (max_attempts BETWEEN 1 AND 20),
      available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      locked_at TIMESTAMPTZ,
      sent_at TIMESTAMPTZ,
      failed_at TIMESTAMPTZ,
      last_error VARCHAR(120),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_email_outbox_ready
      ON email_outbox(status,available_at,created_at)
      WHERE status IN ('queued','processing');

    ALTER TABLE email_outbox ENABLE ROW LEVEL SECURITY;
    ALTER TABLE email_outbox FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON email_outbox
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON email_outbox TO sovereign_app;
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS email_outbox")
