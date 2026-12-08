"""P0: tenant-isolate custom RBAC role catalog rows.

Shared system roles remain readable by every tenant but are immutable to
tenant runtime roles. Tenant-owned roles and mappings are tenant-scoped.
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
    DROP POLICY IF EXISTS roles_tenant_select ON roles;
    DROP POLICY IF EXISTS roles_tenant_insert ON roles;
    DROP POLICY IF EXISTS roles_tenant_update ON roles;
    DROP POLICY IF EXISTS roles_tenant_delete ON roles;

    CREATE POLICY roles_tenant_select ON roles
      FOR SELECT USING (
        tenant_id IS NULL
        OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
      );
    CREATE POLICY roles_tenant_insert ON roles
      FOR INSERT WITH CHECK (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
      );
    CREATE POLICY roles_tenant_update ON roles
      FOR UPDATE
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));
    CREATE POLICY roles_tenant_delete ON roles
      FOR DELETE USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
      );

    ALTER TABLE role_permissions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE role_permissions FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON role_permissions;
    DROP POLICY IF EXISTS role_permissions_tenant_select ON role_permissions;
    DROP POLICY IF EXISTS role_permissions_tenant_insert ON role_permissions;
    DROP POLICY IF EXISTS role_permissions_tenant_update ON role_permissions;
    DROP POLICY IF EXISTS role_permissions_tenant_delete ON role_permissions;

    CREATE POLICY role_permissions_tenant_select ON role_permissions
      FOR SELECT USING (
        EXISTS (
          SELECT 1 FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND (
              r.tenant_id IS NULL
              OR r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
            )
        )
      );
    CREATE POLICY role_permissions_tenant_insert ON role_permissions
      FOR INSERT WITH CHECK (
        EXISTS (
          SELECT 1 FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        )
      );
    CREATE POLICY role_permissions_tenant_update ON role_permissions
      FOR UPDATE
      USING (
        EXISTS (
          SELECT 1 FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        )
      )
      WITH CHECK (
        EXISTS (
          SELECT 1 FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        )
      );
    CREATE POLICY role_permissions_tenant_delete ON role_permissions
      FOR DELETE USING (
        EXISTS (
          SELECT 1 FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        )
      );
    """)


def downgrade():
    op.execute("""
    DROP POLICY IF EXISTS role_permissions_tenant_select ON role_permissions;
    DROP POLICY IF EXISTS role_permissions_tenant_insert ON role_permissions;
    DROP POLICY IF EXISTS role_permissions_tenant_update ON role_permissions;
    DROP POLICY IF EXISTS role_permissions_tenant_delete ON role_permissions;
    ALTER TABLE role_permissions NO FORCE ROW LEVEL SECURITY;
    ALTER TABLE role_permissions DISABLE ROW LEVEL SECURITY;

    DROP POLICY IF EXISTS roles_tenant_select ON roles;
    DROP POLICY IF EXISTS roles_tenant_insert ON roles;
    DROP POLICY IF EXISTS roles_tenant_update ON roles;
    DROP POLICY IF EXISTS roles_tenant_delete ON roles;
    ALTER TABLE roles NO FORCE ROW LEVEL SECURITY;
    ALTER TABLE roles DISABLE ROW LEVEL SECURITY;
    """)
