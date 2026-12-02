from contextlib import contextmanager
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from .config import settings

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

@contextmanager
def db_session(tenant_id: str | None = None, auth_lookup: bool = False):
    """One transaction per unit of work; context variables are transaction-local."""
    session = SessionLocal()
    try:
        if tenant_id is not None:
            session.execute(text("SELECT set_config('app.tenant_id', :value, true)"), {"value": str(tenant_id)})
        if auth_lookup:
            session.execute(text("SELECT set_config('app.auth_lookup', 'true', true)"))
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
