"""P0 foundation: IAM sessions, RLS, audit chain and approvals."""
from alembic import op

revision = "0001_p0_foundation"
down_revision = None
branch_labels = None
depends_on = None

def _run(script: str) -> None:
    """Execute SQL statements individually, preserving semicolons in PL/pgSQL dollar blocks."""
    statements, buffer = [], []
    single = double = dollar = False
    i = 0
    while i < len(script):
        if script.startswith("$$", i) and not single and not double:
            dollar = not dollar
            buffer.extend(["$", "$"])
            i += 2
            continue
        char = script[i]
        if char == "'" and not double and not dollar:
            if single and i + 1 < len(script) and script[i + 1] == "'":
                buffer.extend(["'", "'"])
                i += 2
                continue
            single = not single
        elif char == '"' and not single and not dollar:
            double = not double
        if char == ";" and not single and not double and not dollar:
            statement = "".join(buffer).strip()
            if statement:
                statements.append(statement)
            buffer = []
        else:
            buffer.append(char)
        i += 1
    tail = "".join(buffer).strip()
    if tail:
        statements.append(tail)
    for statement in statements:
        op.execute(statement)

def upgrade():
    _run("""
    CREATE TABLE IF NOT EXISTS tenants (
      id VARCHAR(64) PRIMARY KEY, name VARCHAR(200) NOT NULL, created_at TIMESTAMPTZ DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS users (
      id VARCHAR(64) PRIMARY KEY, email VARCHAR(255) UNIQUE NOT NULL, password_hash TEXT NOT NULL,
      role VARCHAR(40) NOT NULL, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ DEFAULT now()
    );
    ALTER TABLE users ADD COLUMN IF NOT EXISTS mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE;
    ALTER TABLE users ADD COLUMN IF NOT EXISTS mfa_secret TEXT;
    ALTER TABLE users ADD COLUMN IF NOT EXISTS mfa_pending_secret TEXT;

    CREATE TABLE IF NOT EXISTS ai_documents (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      title TEXT NOT NULL, content TEXT NOT NULL, created_by VARCHAR(64), created_at TIMESTAMPTZ DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS financial_alerts (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      alert_type VARCHAR(80) NOT NULL, reference_id VARCHAR(120) NOT NULL,
      risk_score INTEGER NOT NULL, status VARCHAR(30) NOT NULL, explanation TEXT NOT NULL, created_at TIMESTAMPTZ DEFAULT now()
    );
    CREATE TABLE IF NOT EXISTS audit_events (
      id BIGSERIAL PRIMARY KEY, tenant_id VARCHAR(64), actor VARCHAR(120), action VARCHAR(120),
      details JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ DEFAULT now()
    );
    ALTER TABLE audit_events ADD COLUMN IF NOT EXISTS previous_hash CHAR(64);
    ALTER TABLE audit_events ADD COLUMN IF NOT EXISTS event_hash CHAR(64);
    ALTER TABLE audit_events ADD COLUMN IF NOT EXISTS request_id VARCHAR(120);
    CREATE INDEX IF NOT EXISTS ix_audit_events_tenant_id_id ON audit_events(tenant_id,id);

    CREATE TABLE IF NOT EXISTS roles (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) REFERENCES tenants(id),
      role_key VARCHAR(80) NOT NULL, name VARCHAR(120) NOT NULL, is_system BOOLEAN NOT NULL DEFAULT FALSE
    );
    CREATE UNIQUE INDEX IF NOT EXISTS ux_roles_system_key ON roles(role_key) WHERE tenant_id IS NULL;
    CREATE UNIQUE INDEX IF NOT EXISTS ux_roles_tenant_key ON roles(tenant_id,role_key) WHERE tenant_id IS NOT NULL;
    CREATE TABLE IF NOT EXISTS permissions (
      id VARCHAR(64) PRIMARY KEY, permission_key VARCHAR(120) NOT NULL UNIQUE, description TEXT NOT NULL DEFAULT ''
    );
    CREATE TABLE IF NOT EXISTS role_permissions (
      role_id VARCHAR(64) NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
      permission_id VARCHAR(64) NOT NULL REFERENCES permissions(id) ON DELETE CASCADE, PRIMARY KEY(role_id,permission_id)
    );
    CREATE TABLE IF NOT EXISTS user_roles (
      user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      role_id VARCHAR(64) NOT NULL REFERENCES roles(id) ON DELETE CASCADE,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      PRIMARY KEY(user_id,role_id)
    );
    CREATE INDEX IF NOT EXISTS ix_user_roles_tenant_user ON user_roles(tenant_id,user_id);

    CREATE TABLE IF NOT EXISTS user_sessions (
      id VARCHAR(64) PRIMARY KEY, user_id VARCHAR(64) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id), refresh_token_hash CHAR(64) NOT NULL UNIQUE,
      expires_at TIMESTAMPTZ NOT NULL, revoked_at TIMESTAMPTZ, last_used_at TIMESTAMPTZ,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX IF NOT EXISTS ix_user_sessions_tenant_user ON user_sessions(tenant_id,user_id);

    CREATE TABLE IF NOT EXISTS approval_requests (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      requester_id VARCHAR(64) NOT NULL REFERENCES users(id), action_type VARCHAR(120) NOT NULL,
      resource_type VARCHAR(80) NOT NULL, resource_id VARCHAR(120) NOT NULL, reason TEXT NOT NULL,
      payload JSONB NOT NULL DEFAULT '{}'::jsonb, status VARCHAR(20) NOT NULL DEFAULT 'pending',
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(), decided_at TIMESTAMPTZ,
      decided_by VARCHAR(64) REFERENCES users(id),
      CONSTRAINT ck_approval_status CHECK (status IN ('pending','approved','rejected'))
    );
    CREATE TABLE IF NOT EXISTS approval_decisions (
      id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      approval_id VARCHAR(64) NOT NULL REFERENCES approval_requests(id),
      reviewer_id VARCHAR(64) NOT NULL REFERENCES users(id),
      decision VARCHAR(20) NOT NULL CHECK (decision IN ('approved','rejected')),
      comments TEXT NOT NULL DEFAULT '', created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      CONSTRAINT uq_approval_reviewer UNIQUE(approval_id,reviewer_id)
    );
    CREATE INDEX IF NOT EXISTS ix_approval_tenant_status ON approval_requests(tenant_id,status,created_at DESC);

    INSERT INTO permissions(id,permission_key,description) VALUES
      ('perm_ai_chat','ai.chat','Use the institutional AI assistant'),
      ('perm_documents_write','documents.write','Create institutional documents'),
      ('perm_fraud_analyze','fraud.analyze','Analyze transactions for review signals'),
      ('perm_fraud_read','fraud.alerts.read','Read fraud alerts'),
      ('perm_fraud_review','fraud.alerts.review','Review fraud alerts'),
      ('perm_admin_overview','admin.overview.read','Read institution overview'),
      ('perm_approval_request','approval.request','Submit approval requests'),
      ('perm_approval_read','approval.read','Read approval requests'),
      ('perm_approval_review','approval.review','Approve or reject requests'),
      ('perm_audit_read','audit.read','Read audit events'),
      ('perm_permissions_read','permissions.read','Read permission catalog')
    ON CONFLICT(permission_key) DO NOTHING;

    INSERT INTO roles(id,tenant_id,role_key,name,is_system) VALUES
      ('role_platform_admin',NULL,'platform_admin','Platform Administrator',true),
      ('role_institution_admin',NULL,'institution_admin','Institution Administrator',true),
      ('role_risk_analyst',NULL,'risk_analyst','Risk Analyst',true),
      ('role_fraud_analyst',NULL,'fraud_analyst','Fraud Analyst',true),
      ('role_compliance_officer',NULL,'compliance_officer','Compliance Officer',true),
      ('role_employee',NULL,'employee','Standard Employee',true)
    ON CONFLICT DO NOTHING;

    INSERT INTO role_permissions(role_id,permission_id)
      SELECT 'role_platform_admin',id FROM permissions ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT 'role_institution_admin',id FROM permissions WHERE permission_key <> 'permissions.read' ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT 'role_risk_analyst',id FROM permissions
      WHERE permission_key IN ('ai.chat','fraud.analyze','fraud.alerts.read','fraud.alerts.review','admin.overview.read','approval.request','approval.read') ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT 'role_fraud_analyst',id FROM permissions
      WHERE permission_key IN ('ai.chat','fraud.analyze','fraud.alerts.read','fraud.alerts.review','approval.request','approval.read') ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT 'role_compliance_officer',id FROM permissions
      WHERE permission_key IN ('ai.chat','documents.write','approval.request','approval.read') ON CONFLICT DO NOTHING;
    INSERT INTO role_permissions(role_id,permission_id)
      SELECT 'role_employee',id FROM permissions WHERE permission_key IN ('ai.chat','approval.request') ON CONFLICT DO NOTHING;

    INSERT INTO user_roles(user_id,role_id,tenant_id)
      SELECT u.id,r.id,u.tenant_id FROM users u JOIN roles r ON r.role_key=u.role AND r.tenant_id IS NULL
      ON CONFLICT DO NOTHING;

    ALTER TABLE users ENABLE ROW LEVEL SECURITY;
    ALTER TABLE users FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON users;
    CREATE POLICY tenant_isolation ON users
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true),'')
             OR current_setting('app.auth_lookup', true) = 'true')
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true),''));

    ALTER TABLE ai_documents ENABLE ROW LEVEL SECURITY;
    ALTER TABLE ai_documents FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON ai_documents;
    CREATE POLICY tenant_isolation ON ai_documents
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true),''));

    ALTER TABLE financial_alerts ENABLE ROW LEVEL SECURITY;
    ALTER TABLE financial_alerts FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON financial_alerts;
    CREATE POLICY tenant_isolation ON financial_alerts
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true),''));

    ALTER TABLE user_sessions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE user_sessions FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON user_sessions;
    CREATE POLICY tenant_isolation ON user_sessions
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true),''));

    ALTER TABLE user_roles ENABLE ROW LEVEL SECURITY;
    ALTER TABLE user_roles FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON user_roles;
    CREATE POLICY tenant_isolation ON user_roles
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true),''));

    ALTER TABLE approval_requests ENABLE ROW LEVEL SECURITY;
    ALTER TABLE approval_requests FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON approval_requests;
    CREATE POLICY tenant_isolation ON approval_requests
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true),''));

    ALTER TABLE approval_decisions ENABLE ROW LEVEL SECURITY;
    ALTER TABLE approval_decisions FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON approval_decisions;
    CREATE POLICY tenant_isolation ON approval_decisions
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true),''));

    ALTER TABLE audit_events ENABLE ROW LEVEL SECURITY;
    ALTER TABLE audit_events FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS tenant_isolation ON audit_events;
    CREATE POLICY tenant_isolation ON audit_events
      USING (tenant_id = NULLIF(current_setting('app.tenant_id', true),''))
      WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true),''));

    CREATE OR REPLACE FUNCTION prevent_audit_mutation() RETURNS trigger AS $$
    BEGIN
      RAISE EXCEPTION 'audit_events is append-only';
    END;
    $$ LANGUAGE plpgsql;
    DROP TRIGGER IF EXISTS trg_audit_events_immutable ON audit_events;
    CREATE TRIGGER trg_audit_events_immutable BEFORE UPDATE OR DELETE ON audit_events
      FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation();
    DROP TRIGGER IF EXISTS trg_audit_events_no_truncate ON audit_events;
    CREATE TRIGGER trg_audit_events_no_truncate BEFORE TRUNCATE ON audit_events
      FOR EACH STATEMENT EXECUTE FUNCTION prevent_audit_mutation();

    CREATE OR REPLACE FUNCTION prevent_approval_decision_mutation() RETURNS trigger AS $$
    BEGIN
      RAISE EXCEPTION 'approval_decisions is append-only';
    END;
    $$ LANGUAGE plpgsql;
    DROP TRIGGER IF EXISTS trg_approval_decisions_immutable ON approval_decisions;
    CREATE TRIGGER trg_approval_decisions_immutable BEFORE UPDATE OR DELETE ON approval_decisions
      FOR EACH ROW EXECUTE FUNCTION prevent_approval_decision_mutation();
    DROP TRIGGER IF EXISTS trg_approval_decisions_no_truncate ON approval_decisions;
    CREATE TRIGGER trg_approval_decisions_no_truncate BEFORE TRUNCATE ON approval_decisions
      FOR EACH STATEMENT EXECUTE FUNCTION prevent_approval_decision_mutation();

    GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO sovereign_app;
    GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO sovereign_app;
    REVOKE INSERT, UPDATE, DELETE ON roles, permissions, role_permissions FROM sovereign_app;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO sovereign_app;
    ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO sovereign_app;
    """)

def downgrade():
    _run("""
      DROP TRIGGER IF EXISTS trg_audit_events_no_truncate ON audit_events;
      DROP TRIGGER IF EXISTS trg_audit_events_immutable ON audit_events;
      DROP TRIGGER IF EXISTS trg_approval_decisions_no_truncate ON approval_decisions;
      DROP TRIGGER IF EXISTS trg_approval_decisions_immutable ON approval_decisions;
      DROP FUNCTION IF EXISTS prevent_audit_mutation();
      DROP FUNCTION IF EXISTS prevent_approval_decision_mutation();
      ALTER TABLE audit_events DISABLE ROW LEVEL SECURITY;
      ALTER TABLE approval_decisions DISABLE ROW LEVEL SECURITY;
      ALTER TABLE approval_requests DISABLE ROW LEVEL SECURITY;
      ALTER TABLE user_roles DISABLE ROW LEVEL SECURITY;
      ALTER TABLE user_sessions DISABLE ROW LEVEL SECURITY;
      ALTER TABLE financial_alerts DISABLE ROW LEVEL SECURITY;
      ALTER TABLE ai_documents DISABLE ROW LEVEL SECURITY;
      ALTER TABLE users DISABLE ROW LEVEL SECURITY;
      DROP TABLE IF EXISTS approval_decisions;
      DROP TABLE IF EXISTS approval_requests;
      DROP TABLE IF EXISTS user_sessions;
      DROP TABLE IF EXISTS user_roles;
      DROP TABLE IF EXISTS role_permissions;
      DROP TABLE IF EXISTS permissions;
      DROP TABLE IF EXISTS roles;
    """)
