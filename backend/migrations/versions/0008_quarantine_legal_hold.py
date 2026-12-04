"""P1: legal hold controls for quarantine evidence."""
from alembic import op

revision = "0008_quarantine_legal_hold"
down_revision = "0007_document_quarantine"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    ALTER TABLE document_quarantine_evidence
      ADD COLUMN purge_state VARCHAR(16) NOT NULL DEFAULT 'active' CHECK (purge_state IN ('active','pending')),
      ADD COLUMN legal_hold BOOLEAN NOT NULL DEFAULT FALSE,
      ADD COLUMN legal_hold_reason VARCHAR(2000),
      ADD COLUMN legal_hold_by VARCHAR(64) REFERENCES users(id),
      ADD COLUMN legal_hold_at TIMESTAMPTZ,
      ADD COLUMN legal_hold_released_by VARCHAR(64) REFERENCES users(id),
      ADD COLUMN legal_hold_released_at TIMESTAMPTZ,
      ADD COLUMN legal_hold_release_note VARCHAR(2000);
    CREATE INDEX ix_quarantine_expiry ON document_quarantine_evidence(expires_at)
      WHERE legal_hold = FALSE;
    INSERT INTO permissions(id,permission_key,description) VALUES
      ('perm_documents_quarantine_hold','documents.quarantine.hold','Place or release legal holds on quarantine evidence')
    ON CONFLICT(permission_key) DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id FROM roles r CROSS JOIN permissions p
      WHERE r.role_key IN ('platform_admin','institution_admin')
        AND p.permission_key='documents.quarantine.hold'
      ON CONFLICT DO NOTHING;
    """)


def downgrade():
    op.execute("""
    DELETE FROM role_permissions WHERE permission_id IN
      (SELECT id FROM permissions WHERE permission_key='documents.quarantine.hold');
    DELETE FROM permissions WHERE permission_key='documents.quarantine.hold';
    DROP INDEX IF EXISTS ix_quarantine_expiry;
    ALTER TABLE document_quarantine_evidence
      DROP COLUMN IF EXISTS legal_hold_release_note,
      DROP COLUMN IF EXISTS purge_state,
      DROP COLUMN IF EXISTS legal_hold_released_at,
      DROP COLUMN IF EXISTS legal_hold_released_by,
      DROP COLUMN IF EXISTS legal_hold_at,
      DROP COLUMN IF EXISTS legal_hold_by,
      DROP COLUMN IF EXISTS legal_hold_reason,
      DROP COLUMN IF EXISTS legal_hold;
    """)
