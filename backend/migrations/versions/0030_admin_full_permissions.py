"""Grant tenant administrators all permission-gated operations.

Revision ID: 0030_admin_full_permissions
Revises: 0029_data_collection_imports
"""
from alembic import op

revision = "0030_admin_full_permissions"
down_revision = "0029_data_collection_imports"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      INSERT INTO permissions(id, permission_key, description)
      VALUES (
        'perm_all_operations',
        '*',
        'All permission-gated operations within the assigned tenant'
      )
      ON CONFLICT (permission_key) DO NOTHING;

      INSERT INTO role_permissions(role_id, permission_id)
      SELECT r.id, p.id
      FROM roles r
      CROSS JOIN permissions p
      WHERE r.tenant_id IS NULL
        AND r.role_key IN ('platform_admin', 'institution_admin')
        AND p.permission_key = '*'
      ON CONFLICT DO NOTHING;
    """)


def downgrade():
    op.execute("""
      DELETE FROM role_permissions
      WHERE permission_id IN (
        SELECT id FROM permissions WHERE permission_key = '*'
      );
      DELETE FROM permissions WHERE permission_key = '*';
    """)
