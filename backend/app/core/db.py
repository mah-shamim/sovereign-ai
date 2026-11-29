from contextlib import contextmanager
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from .config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

@contextmanager
def db_session():
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

def init_db():
    with engine.begin() as conn:
        conn.execute(text('''CREATE TABLE IF NOT EXISTS tenants (
            id VARCHAR(64) PRIMARY KEY, name VARCHAR(200) NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS users (
            id VARCHAR(64) PRIMARY KEY, email VARCHAR(255) UNIQUE NOT NULL, password_hash TEXT NOT NULL,
            role VARCHAR(40) NOT NULL, tenant_id VARCHAR(64) NOT NULL REFERENCES tenants(id),
            active BOOLEAN DEFAULT TRUE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS ai_documents (
            id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL, title TEXT NOT NULL,
            content TEXT NOT NULL, created_by VARCHAR(64), created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS financial_alerts (
            id VARCHAR(64) PRIMARY KEY, tenant_id VARCHAR(64) NOT NULL, alert_type VARCHAR(80) NOT NULL,
            reference_id VARCHAR(120) NOT NULL, risk_score INTEGER NOT NULL, status VARCHAR(30) NOT NULL,
            explanation TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )'''))
        conn.execute(text('''CREATE TABLE IF NOT EXISTS audit_events (
            id BIGSERIAL PRIMARY KEY, tenant_id VARCHAR(64), actor VARCHAR(120), action VARCHAR(120),
            details JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )'''))
