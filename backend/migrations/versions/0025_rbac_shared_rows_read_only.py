"""P0 follow-up: make shared RBAC catalog rows read-only to tenant runtimes.

Revision 0024 enabled tenant-aware reads but its shared-row predicate was also
used for writes. This migration separates SELECT from mutation policies.
"""
from alembic import op

revision = "0025_rbac_shared_rows_read_only"
down_revision = "0024_role_catalog_rls"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    DROP POLICY IF EXISTS tenant_isolation ON roles;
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

    DROP POLICY IF EXISTS tenant_isolation ON role_permissions;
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

    DROP POLICY IF EXISTS roles_tenant_select ON roles;
    DROP POLICY IF EXISTS roles_tenant_insert ON roles;
    DROP POLICY IF EXISTS roles_tenant_update ON roles;
    DROP POLICY IF EXISTS roles_tenant_delete ON roles;

    CREATE POLICY tenant_isolation ON roles
      USING (
        tenant_id IS NULL
        OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
      )
      WITH CHECK (
        tenant_id IS NULL
        OR tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
      );
    CREATE POLICY tenant_isolation ON role_permissions
      USING (
        EXISTS (
          SELECT 1 FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND (
              r.tenant_id IS NULL
              OR r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
            )
        )
      )
      WITH CHECK (
        EXISTS (
          SELECT 1 FROM roles AS r
          WHERE r.id = role_permissions.role_id
            AND (
              r.tenant_id IS NULL
              OR r.tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
            )
        )
      );
    """)
