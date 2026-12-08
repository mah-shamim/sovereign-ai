"""P0: tenant-isolate custom RBAC role catalog rows.

System roles (tenant_id IS NULL) remain globally readable. Custom roles and
their permission mappings are visible only inside their owning tenant.
"""
from alembic import op

revision = "0024_role_catalog_rls"
down_revision = "0023_banker_stmt_ingest"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    ALTER TABLE roles ENABLE ROW LEVEL SECURITY;
    ALTER TABLE roles FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON roles;
    CREATE POLICY tenant_isolation ON roles
      USING (
        tenant_id IS NULL
        OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
      )
      WITH CHECK (
        tenant_id IS NULL
        OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
      );

    ALTER TABLE role_permissions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON role_permissions;
    CREATE POLICY tenant_isolation ON role_permissions
      USING (
        EXISTS (
          SELECT 1
          FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND (
              r.tenant_id IS NULL
              OR r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
            )
        )
      )
      WITH CHECK (
        EXISTS (
          SELECT 1
          FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND (
              r.tenant_id IS NULL
              OR r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
            )
        )
      );
    """)


def downgrade():
    op.execute("""
    DROP POLICY IF EXISTS tenant_isolation ON role_permissions;
    ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY;
    ALTER TABLE role_permissions DISABLE ROW LEVEL SECURITY;

    DROP POLICY IF EXISTS tenant_isolation ON roles;
    ALTER TABLE roles NO FORCE ROW LEVEL SECURITY;
    ALTER TABLE roles DISABLE ROW LEVEL SECURITY;
    """)
