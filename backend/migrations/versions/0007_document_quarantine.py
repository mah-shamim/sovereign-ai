"""P1: tenant-isolated malware quarantine evidence metadata."""
from alembic import op

revision = "0007_document_quarantine"
down_revision = "0006_mfa_recovery_codes"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE document_quarantine_evidence (
      id VARCHAR(64) PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      sha256 CHAR(64) NOT NULL,
      size_bytes BIGINT NOT NULL CHECK (size_bytes > 0 AND size_bytes <= 12582912),
      original_filename VARCHAR(255) NOT NULL,
      media_type VARCHAR(120) NOT NULL,
      reason VARCHAR(80) NOT NULL,
      scanner VARCHAR(40) NOT NULL DEFAULT 'clamav',
      storage_key VARCHAR(80) NOT NULL UNIQUE,
      status VARCHAR(32) NOT NULL DEFAULT 'quarantined'
        CHECK (status IN ('quarantined','confirmed_malicious','false_positive')),
      reviewed_by VARCHAR(64) REFERENCES users(id),
      reviewed_at TIMESTAMPTZ,
      review_note VARCHAR(2000),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      expires_at TIMESTAMPTZ NOT NULL DEFAULT (now() + interval '30 days')
    );
    CREATE INDEX ix_quarantine_tenant_created
      ON document_quarantine_evidence(tenant_id,created_at DESC);
    ALTER TABLE document_quarantine_evidence ENABLE ROW LEVEL SECURITY;
    ALTER TABLE document_quarantine_evidence FORCE ROW LEVEL SECURITY;
    CREATE POLICY tenant_isolation ON document_quarantine_evidence
      USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
    GRANT SELECT,INSERT,UPDATE,DELETE ON document_quarantine_evidence TO sovereign_app;

    INSERT INTO permissions(id,permission_key,description) VALUES
      ('perm_documents_quarantine_read','documents.quarantine.read','Read malware quarantine evidence metadata'),
      ('perm_documents_quarantine_review','documents.quarantine.review','Review malware quarantine evidence')
    ON CONFLICT(permission_key) DO NOTHING;

    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key IN ('platform_admin','institution_admin')
        AND p.permission_key IN ('documents.quarantine.read','documents.quarantine.review')
      ON CONFLICT DO NOTHING;
    """)


def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS document_quarantine_evidence;
    DELETE FROM permissions WHERE permission_key IN
      ('documents.quarantine.read','documents.quarantine.review');
    """)
