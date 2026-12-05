"""Durable tenant-scoped audit delivery outbox for external SIEM/WORM gateways."""
from alembic import op

revision = "0015_audit_delivery_outbox"
down_revision = "0014_approval_expiry"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE audit_delivery_outbox (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      event_id BIGINT NOT NULL REFERENCES audit_events(id),
      status VARCHAR(16) NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','processing','delivered','dead')),
      attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
      max_attempts INTEGER NOT NULL DEFAULT 12 CHECK (max_attempts BETWEEN 1 AND 30),
      available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      locked_at TIMESTAMPTZ,
      delivered_at TIMESTAMPTZ,
      last_error VARCHAR(120),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      CONSTRAINT uq_audit_delivery_event UNIQUE (tenant_id,event_id)
    );
    CREATE INDEX ix_audit_delivery_ready
      ON audit_delivery_outbox(status,available_at,created_at)
      WHERE status IN ('queued','processing');
    ALTER TABLE audit_delivery_outbox ENABLE ROW LEVEL SECURITY;
    ALTER TABLE audit_delivery_outbox FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON audit_delivery_outbox
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE ON audit_delivery_outbox TO sovereign_app;
    """)
    

def downgrade():
    op.execute("DROP TABLE IF EXISTS audit_delivery_outbox")
