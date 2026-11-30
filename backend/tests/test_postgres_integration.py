from sqlalchemy import inspect, text

from app.core.db import engine, init_db


def test_postgres_schema_and_transaction_roundtrip():
    # This test runs only against the ephemeral PostgreSQL service in CI.
    assert engine.dialect.name == "postgresql"
    init_db()

    inspector = inspect(engine)
    expected = {"tenants", "users", "ai_documents", "financial_alerts", "audit_events"}
    assert expected.issubset(set(inspector.get_table_names()))

    with engine.begin() as connection:
        connection.execute(text("CREATE TEMP TABLE ci_roundtrip (value TEXT NOT NULL)"))
        connection.execute(text("INSERT INTO ci_roundtrip(value) VALUES ('postgres-ok')"))
        value = connection.execute(text("SELECT value FROM ci_roundtrip")).scalar_one()
        assert value == "postgres-ok"
