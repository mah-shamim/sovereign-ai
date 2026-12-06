"""Durable tenant-scoped model registry and audit chain."""
from alembic import op

revision = "0018_durable_model_governance"
down_revision = "0017_demo_lending_trade"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
    CREATE TABLE model_releases (
      id BIGSERIAL PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      model_name VARCHAR(160) NOT NULL,
      version VARCHAR(40) NOT NULL,
      artifact_sha256 CHAR(64) NOT NULL CHECK (artifact_sha256 ~ '^[a-f0-9]{64}$'),
      prompt_sha256 CHAR(64) NOT NULL CHECK (prompt_sha256 ~ '^[a-f0-9]{64}$'),
      benchmark_id VARCHAR(160) NOT NULL,
      benchmark_passed BOOLEAN NOT NULL DEFAULT FALSE,
      author_user_id VARCHAR(64) NOT NULL REFERENCES users(id),
      approver_user_id VARCHAR(64) REFERENCES users(id),
      state VARCHAR(16) NOT NULL DEFAULT 'draft'
        CHECK (state IN ('draft','validated','approved','active','rolled_back','rejected')),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      UNIQUE (tenant_id, model_name, version),
      CHECK (approver_user_id IS NULL OR approver_user_id <> author_user_id)
    );
    CREATE INDEX ix_model_releases_tenant_model
      ON model_releases(tenant_id, model_name, created_at DESC);

    CREATE TABLE active_model_releases (
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      model_name VARCHAR(160) NOT NULL,
      version VARCHAR(40) NOT NULL,
      created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      PRIMARY KEY (tenant_id, model_name),
      FOREIGN KEY (tenant_id, model_name, version)
        REFERENCES model_releases(tenant_id, model_name, version)
    );

    CREATE TABLE model_governance_audit (
      id BIGSERIAL PRIMARY KEY,
      tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
      event JSONB NOT NULL,
      previous_hash CHAR(64) NOT NULL CHECK (previous_hash ~ '^[a-f0-9]{64}$'),
      event_hash CHAR(64) NOT NULL CHECK (event_hash ~ '^[a-f0-9]{64}$'),
      created_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_model_governance_audit_tenant_id
      ON model_governance_audit(tenant_id, id);

    DO $$
    DECLARE t TEXT;
    BEGIN
      FOREACH t IN ARRAY ARRAY['model_releases','active_model_releases','model_governance_audit'] LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
        EXECUTE format(
          'CREATE POLICY tenant_isolation ON %I USING (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),'''')) WITH CHECK (tenant_id = NULLIF(current_setting(''app.tenant_id'',true),''''))',
          t
        );
      END LOOP;
    END $$;
    GRANT SELECT, INSERT, UPDATE, DELETE ON model_releases, active_model_releases TO sovereign_app;
    GRANT SELECT, INSERT, UPDATE, DELETE ON model_governance_audit TO sovereign_app;
    GRANT USAGE, SELECT ON SEQUENCE model_releases_id_seq, model_governance_audit_id_seq TO sovereign_app;
    """)
    
def downgrade():
    op.execute("""
    DROP TABLE IF EXISTS active_model_releases;
    DROP TABLE IF EXISTS model_governance_audit;
    DROP TABLE IF EXISTS model_releases;
    """)
