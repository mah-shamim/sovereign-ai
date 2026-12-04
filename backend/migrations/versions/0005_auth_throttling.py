"""P0: shared database-backed login throttling."""
from alembic import op

revision = "0005_auth_throttling"
down_revision = "0004_business_domains"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""
    CREATE TABLE auth_login_attempts (
      key_hash CHAR(64) PRIMARY KEY,
      failures INTEGER NOT NULL DEFAULT 0 CHECK(failures >= 0),
      window_started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
      locked_until TIMESTAMPTZ,
      updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
    );
    CREATE INDEX ix_auth_login_locked_until ON auth_login_attempts(locked_until);
    GRANT SELECT,INSERT,UPDATE,DELETE ON auth_login_attempts TO sovereign_app;
    """)

def downgrade():
    op.execute("DROP TABLE IF EXISTS auth_login_attempts")
