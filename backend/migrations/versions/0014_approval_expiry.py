"""Add expiry enforcement to maker-checker approval requests."""
from alembic import op

revision = "0014_approval_expiry"
down_revision = "0013_tenant_saml_sso"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    ALTER TABLE approval_requests
      ADD COLUMN expires_at TIMESTAMPTZ;
    UPDATE approval_requests
      SET expires_at = created_at + interval '7 days'
      WHERE expires_at IS NULL;
    ALTER TABLE approval_requests
      ALTER COLUMN expires_at SET NOT NULL,
      ALTER COLUMN expires_at SET DEFAULT (now() + interval '7 days');
    ALTER TABLE approval_requests DROP CONSTRAINT IF EXISTS ck_approval_status;
    ALTER TABLE approval_requests
      ADD CONSTRAINT ck_approval_status
      CHECK (status IN ('pending','approved','rejected','expired'));
    CREATE INDEX IF NOT EXISTS ix_approval_pending_expiry
      ON approval_requests(tenant_id,expires_at)
      WHERE status='pending';
    """)


def downgrade():
    op.execute("""
    DROP INDEX IF EXISTS ix_approval_pending_expiry;
    ALTER TABLE approval_requests DROP CONSTRAINT IF EXISTS ck_approval_status;
    ALTER TABLE approval_requests
      ADD CONSTRAINT ck_approval_status
      CHECK (status IN ('pending','approved','rejected'));
    ALTER TABLE approval_requests DROP COLUMN IF EXISTS expires_at;
    """)
