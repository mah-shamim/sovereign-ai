"""Durable tenant-scoped data lineage chain."""
from alembic import op

revision = "0019_durable_data_lineage"
down_revision = "0018_durable_model_governance"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE data_lineage_events (
      id BIGSERIAL PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      dataset_id VARCHAR(160) NOT NULL,
      action VARCHAR(64) NOT NULL,
      source_ref VARCHAR(512) NOT NULL,
      actor_id VARCHAR(64) NOT NULL,
      previous_hash CHAR(64) NOT NULL CHECK (previous_hash ~ '^[a-f0-9]{64}$'),
      event_hash CHAR(64) NOT NULL CHECK (event_hash ~ '^[a-f0-9]{64}$'),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_data_lineage_tenant_dataset_id
      ON data_lineage_events(tenant_id, dataset_id, id);
    CREATE UNIQUE INDEX uq_data_lineage_tenant_event_hash
      ON data_lineage_events(tenant_id, event_hash);
    ALTER TABLE data_lineage_events ENABLE ROW LEVEL SECURITY;
    ALTER TABLE data_lineage_events FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON data_lineage_events
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT, INSERT ON data_lineage_events TO sovereign_app;
    GRANT USAGE, SELECT ON SEQUENCE data_lineage_events_id_seq TO sovereign_app;
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS data_lineage_events")
