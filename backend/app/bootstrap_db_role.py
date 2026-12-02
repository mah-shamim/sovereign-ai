"""Create/update the least-privilege runtime role before running migrations."""
from psycopg import connect, sql
from app.core.config import settings

def _psycopg_url(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)

def main():
    admin_url = settings.migration_database_url
    password = settings.postgres_app_password
    if not admin_url:
        raise RuntimeError("MIGRATION_DATABASE_URL must identify the schema-owner/admin connection.")
    if not password or len(password) < 24:
        raise RuntimeError("POSTGRES_APP_PASSWORD must be configured with at least 24 characters.")
    role = "sovereign_app"
    with connect(_psycopg_url(admin_url), autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (role,)).fetchone()
        statement = sql.SQL("ALTER ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS PASSWORD {}" if exists else
                            "CREATE ROLE {} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS PASSWORD {}")
        conn.execute(statement.format(sql.Identifier(role), sql.Literal(password)))
        db_name = conn.execute("SELECT current_database()").fetchone()[0]
        owner = conn.execute("SELECT current_user").fetchone()[0]
        conn.execute(sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(sql.Identifier(db_name), sql.Identifier(role)))
        conn.execute(sql.SQL("GRANT USAGE ON SCHEMA public TO {}").format(sql.Identifier(role)))
        conn.execute(sql.SQL("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO {}").format(sql.Identifier(role)))
        conn.execute(sql.SQL("GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO {}").format(sql.Identifier(role)))
        conn.execute(sql.SQL("ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {}").format(sql.Identifier(owner), sql.Identifier(role)))
        conn.execute(sql.SQL("ALTER DEFAULT PRIVILEGES FOR ROLE {} IN SCHEMA public GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO {}").format(sql.Identifier(owner), sql.Identifier(role)))
    print("Runtime database role sovereign_app is ready (NOSUPERUSER, NOBYPASSRLS).")

if __name__ == "__main__":
    main()
