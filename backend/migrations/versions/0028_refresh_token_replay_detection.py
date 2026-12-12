"""Persist consumed refresh-token hashes to detect replay and revoke sessions.

Revision ID: 0028_refresh_token_replay_detection
Revises: 0027_shared_fraud_investigation
"""
from alembic import op

revision = "0028_refresh_token_replay_detection"
down_revision = "0027_shared_fraud_investigation"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
      CREATE TABLE user_session_refresh_history (
        id VARCHAR(64) PRIMARY KEY,
        tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
        session_id VARCHAR(64) NOT NULL REFERENCES user_sessions(id) ON DELETE CASCADE,
        token_hash CHAR(64) NOT NULL UNIQUE,
        consumed_at TIMESTAMPTZ NOT NULL DEFAULT now()
      );
      CREATE INDEX ix_session_refresh_history_session
        ON user_session_refresh_history(tenant_id,session_id,consumed_at DESC);
      ALTER TABLE user_session_refresh_history ENABLE ROW LEVEL SECURITY;
      ALTER TABLE user_session_refresh_history FORCE ROW LEVEL SECURITY;
      CREATE POLICY tenant_isolation ON user_session_refresh_history
        USING (tenant_id = NULLIF(current_setting('app.tenant_id',true),''))
        WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id',true),''));
      GRANT SELECT,INSERT,DELETE ON user_session_refresh_history TO sovereign_app;
    """)


def downgrade():
    op.execute("DROP TABLE IF EXISTS user_session_refresh_history")
