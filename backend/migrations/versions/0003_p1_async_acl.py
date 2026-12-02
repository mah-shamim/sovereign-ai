"""P1 async ingestion, document ACL and evaluation metadata."""
from alembic import op

revision = "0003_p1_async_acl"
down_revision = "0002_p1_ai_core_rag"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""
    ALTER TABLE ai_documents
      ADD COLUMN processing_status VARCHAR(24) NOT NULL DEFAULT 'indexed',
      ADD COLUMN processing_error TEXT,
      ADD COLUMN updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
    CREATE TABLE document_acl (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      document_id VARCHAR(64) NOT NULL REFERENCES ai_documents(id) ON DELETE CASCADE,
      principal_type VARCHAR(12) NOT NULL CHECK (principal_type IN ('user','role')),
      principal_id VARCHAR(64) NOT NULL,
      permission VARCHAR(12) NOT NULL CHECK (permission IN ('read','write','admin')),
      granted_by VARCHAR(64) NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE(document_id,principal_type,principal_id,permission)
    );
    CREATE INDEX ix_document_acl_lookup ON document_acl(tenant_id,document_id,principal_type,principal_id);
    ALTER TABLE document_acl ENABLE ROW LEVEL SECURITY;
    ALTER TABLE document_acl FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON document_acl
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    CREATE TABLE document_ingestion_jobs (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      document_id VARCHAR(64) NOT NULL REFERENCES ai_documents(id) ON DELETE CASCADE,
      payload JSONB NOT NULL,
      status VARCHAR(16) NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued','running','succeeded','failed')),
      attempts INTEGER NOT NULL DEFAULT 0,
      max_attempts INTEGER NOT NULL DEFAULT 3,
      available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      locked_at TIMESTAMPTZ,
      last_error TEXT,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      finished_at TIMESTAMPTZ
    );
    CREATE INDEX ix_ingestion_claim ON document_ingestion_jobs(status,available_at,created_at);
    ALTER TABLE document_ingestion_jobs ENABLE ROW LEVEL SECURITY;
    ALTER TABLE document_ingestion_jobs FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON document_ingestion_jobs
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON document_acl,document_ingestion_jobs TO sovereign_app;
    INSERT INTO permissions(id,permission_key,description) VALUES
      ('perm_documents_acl_manage','documents.acl.manage','Manage document access controls'),
      ('perm_documents_jobs_read','documents.jobs.read','Read document ingestion status'),
      ('perm_ai_evaluations_run','ai.evaluations.run','Run AI evaluation suites')
    ON CONFLICT(permission_key) DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key IN ('platform_admin','institution_admin')
        AND p.permission_key IN ('documents.acl.manage','documents.jobs.read','ai.evaluations.run')
      ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key IN ('risk_analyst','fraud_analyst','compliance_officer')
        AND p.permission_key IN ('documents.jobs.read','ai.evaluations.run')
      ON CONFLICT DO NOTHING;
    """)
    
def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS document_ingestion_jobs;
    DROP TABLE IF EXISTS document_acl;
    ALTER TABLE ai_documents DROP COLUMN IF EXISTS processing_status;
    ALTER TABLE ai_documents DROP COLUMN IF EXISTS processing_error;
    ALTER TABLE ai_documents DROP COLUMN IF EXISTS updated_at;
    DELETE FROM permissions WHERE permission_key IN
      ('documents.acl.manage','documents.jobs.read','ai.evaluations.run');
    """)
