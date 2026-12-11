"""Grant tenant administrators permission to manage institution users.

Revision ID: 0026_admin_user_management
Revises: 0025_rbac_shared_rows_read_only
"""
from alembic import op

revision = "0026_admin_user_management"
down_revision = "0025_rbac_shared_rows_read_only"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      INSERT INTO permissions(id,permission_key,description)
      VALUES ('perm_users_manage','users.manage','Create users, manage account status and assign existing roles')
      ON CONFLICT (permission_key) DO NOTHING;

      INSERT INTO role_permissions(role_id,permission_id)
      SELECT r.id,p.id
      FROM roles r CROSS JOIN permissions p
      WHERE r.tenant_id IS NULL
        AND r.role_key IN ('platform_admin','institution_admin')
        AND p.permission_key='users.manage'
      ON CONFLICT DO NOTHING;
    """)


def downgrade():
    op.execute("""
      DELETE FROM role_permissions
      WHERE permission_id IN (SELECT id FROM permissions WHERE permission_key='users.manage');
      DELETE FROM permissions WHERE permission_key='users.manage';
    """)
