"""Global sanctions source snapshots, versioned records and tenant screening history."""
from alembic import op

revision = "0016_global_sanctions_screening"
down_revision = "0015_audit_delivery_outbox"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE sanctions_source_snapshots (
      id VARCHAR(64) PRIMARY KEY,
      source_id VARCHAR(80) NOT NULL,
      status VARCHAR(16) NOT NULL CHECK(status IN ('loading','active','superseded')),
      source_updated_at TIMESTAMPTZ,
      fetched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      payload_sha256 CHAR(64) NOT NULL,
      record_count INTEGER NOT NULL DEFAULT 0 CHECK(record_count >= 0),
      parser_version VARCHAR(80) NOT NULL,
      metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE UNIQUE INDEX uq_sanctions_one_active_snapshot
      ON sanctions_source_snapshots(source_id) WHERE status='active';
    CREATE INDEX ix_sanctions_snapshots_source_time
      ON sanctions_source_snapshots(source_id,fetched_at DESC);

    CREATE TABLE sanctions_records (
      id VARCHAR(64) PRIMARY KEY,
      source_id VARCHAR(80) NOT NULL,
      source_record_id VARCHAR(200) NOT NULL,
      snapshot_id VARCHAR(64) NOT NULL REFERENCES sanctions_source_snapshots(id),
      active BOOLEAN NOT NULL DEFAULT TRUE,
      entity_type VARCHAR(40) NOT NULL DEFAULT 'unknown',
      primary_name TEXT NOT NULL,
      names JSONB NOT NULL DEFAULT '[]'::jsonb,
      identifiers JSONB NOT NULL DEFAULT '[]'::jsonb,
      jurisdiction VARCHAR(16) NOT NULL DEFAULT '',
      list_id VARCHAR(160) NOT NULL DEFAULT '',
      programme TEXT NOT NULL DEFAULT '',
      measures JSONB NOT NULL DEFAULT '[]'::jsonb,
      legal_basis JSONB NOT NULL DEFAULT '[]'::jsonb,
      effective_from DATE,
      effective_to DATE,
      source_url TEXT NOT NULL DEFAULT '',
      source_updated_at TIMESTAMPTZ,
      payload_sha256 CHAR(64) NOT NULL,
      payload JSONB NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      CONSTRAINT uq_sanctions_record_snapshot UNIQUE(source_id,source_record_id,snapshot_id)
    );
    CREATE INDEX ix_sanctions_records_active_name
      ON sanctions_records(source_id,lower(primary_name)) WHERE active;
    CREATE INDEX ix_sanctions_records_active_jurisdiction
      ON sanctions_records(jurisdiction,source_id) WHERE active;
    CREATE INDEX ix_sanctions_records_names_gin ON sanctions_records USING GIN(names);
    CREATE INDEX ix_sanctions_records_identifiers_gin ON sanctions_records USING GIN(identifiers);

    -- Reference datasets are shared, read-only to the application role.
    ALTER TABLE sanctions_source_snapshots ENABLE ROW LEVEL SECURITY;
    ALTER TABLE sanctions_source_snapshots FORCE ROW LEVEL SECURITY;
    CREATE POLICY sanctions_snapshot_public_read ON sanctions_source_snapshots
      FOR SELECT USING (true);
    ALTER TABLE sanctions_records ENABLE ROW LEVEL SECURITY;
    ALTER TABLE sanctions_records FORCE ROW LEVEL SECURITY;
    CREATE POLICY sanctions_records_public_read ON sanctions_records
      FOR SELECT USING (true);
    GRANT SELECT ON sanctions_source_snapshots,sanctions_records TO sovereign_app;

    CREATE TABLE sanctions_screening_queries (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      actor_id VARCHAR(64) NOT NULL REFERENCES users(id),
      subject_type VARCHAR(32) NOT NULL CHECK(subject_type IN ('person','organization','vessel','aircraft','other')),
      subject_name TEXT NOT NULL DEFAULT '',
      identifiers JSONB NOT NULL DEFAULT '[]'::jsonb,
      outcome VARCHAR(32) NOT NULL CHECK(outcome IN ('possible_match','no_match','insufficient_data')),
      candidate_count INTEGER NOT NULL DEFAULT 0 CHECK(candidate_count >= 0),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_sanctions_screening_tenant_time
      ON sanctions_screening_queries(tenant_id,created_at DESC);
    ALTER TABLE sanctions_screening_queries ENABLE ROW LEVEL SECURITY;
    ALTER TABLE sanctions_screening_queries FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON sanctions_screening_queries
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT ON sanctions_screening_queries TO sovereign_app;

    INSERT INTO permissions(id,permission_key,description) VALUES
      ('perm_sanctions_sources_read','sanctions.sources.read','Read global sanctions source status'),
      ('perm_sanctions_screen','sanctions.screen','Run advisory sanctions screening')
    ON CONFLICT(permission_key) DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key IN ('platform_admin','institution_admin','compliance_officer')
        AND p.permission_key IN ('sanctions.sources.read','sanctions.screen')
      ON CONFLICT DO NOTHING;
    """)


def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS sanctions_screening_queries;
    DROP TABLE IF EXISTS sanctions_records;
    DROP TABLE IF EXISTS sanctions_source_snapshots;
    DELETE FROM permissions WHERE permission_key IN ('sanctions.sources.read','sanctions.screen');
    """)
