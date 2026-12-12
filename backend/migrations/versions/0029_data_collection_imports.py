"""Track tenant-scoped data imports and source lineage.

Revision ID: 0029_data_collection_imports
Revises: 0028_refresh_token_replay_detection
"""
from alembic import op

revision = "0029_data_collection_imports"
down_revision = "0028_refresh_token_replay_detection"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      CREATE TABLE data_import_jobs (
        id VARCHAR(64) PRIMARY KEY,
        tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
        data_type VARCHAR(32) NOT NULL CHECK (data_type IN ('accounts','transactions')),
        source_name VARCHAR(255) NOT NULL,
        source_format VARCHAR(8) NOT NULL CHECK (source_format IN ('csv','xlsx')),
        status VARCHAR(20) NOT NULL CHECK (status IN ('completed','completed_with_errors','failed')),
        rows_total INTEGER NOT NULL DEFAULT 0 CHECK (rows_total >= 0),
        rows_created INTEGER NOT NULL DEFAULT 0 CHECK (rows_created >= 0),
        rows_skipped INTEGER NOT NULL DEFAULT 0 CHECK (rows_skipped >= 0),
        error_summary JSONB NOT NULL DEFAULT '[]'::jsonb,
        created_by VARCHAR(64) NOT NULL REFERENCES users(id),
        created_at TIMESTAMPTZ NOT NULL DEFAULT now()
      );
      CREATE INDEX ix_data_import_jobs_tenant_created
        ON data_import_jobs(tenant_id,created_at DESC);
      ALTER TABLE data_import_jobs ENABLE ROW LEVEL SECURITY;
      ALTER TABLE data_import_jobs FORCE ROW LEVEL SECURITY;
      CREATE POLICY tenant_isolation ON data_import_jobs
        USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
      GRANT SELECT,INSERT ON data_import_jobs TO sovereign_app;
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS data_import_jobs")
