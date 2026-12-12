"""Allow both risk analysts and fraud analysts to update fraud investigation cases.

Revision ID: 0027_shared_fraud_investigation
Revises: 0026_admin_user_management
"""
from alembic import op

revision = "0027_shared_fraud_investigation"
down_revision = "0026_admin_user_management"
branch_labels = None
depends_on = None


def upgrade():
    # Shared least-privilege catalog: risk_analyst receives only the specific
    # fraud-case write capability; no broader fraud or administrative grants.
    op.execute("""
      INSERT INTO role_permissions(role_id, permission_id)
      SELECT r.id, p.id
      FROM roles AS r
      CROSS JOIN permissions AS p
      WHERE r.tenant_id IS NULL
        AND r.role_key = 'risk_analyst'
        AND p.permission_key = 'fraud.cases.write'
      ON CONFLICT DO NOTHING;
    """)


def downgrade():
    op.execute("""
      DELETE FROM role_permissions
      WHERE role_id IN (
        SELECT id FROM roles
        WHERE tenant_id IS NULL AND role_key = 'risk_analyst'
      )
      AND permission_id IN (
        SELECT id FROM permissions
        WHERE permission_key = 'fraud.cases.write'
      );
    """)
