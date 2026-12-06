import pytest

from app.core.config import settings
from app.scripts.seed_demo import seed_demo


def test_demo_seed_refuses_production(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "bootstrap_tenant_id", "sovereign-demo-bank")
    with pytest.raises(RuntimeError, match="disabled in production"):
        seed_demo()


def test_demo_seed_refuses_non_demo_tenant(monkeypatch):
    monkeypatch.setattr(settings, "environment", "development")
    monkeypatch.setattr(settings, "bootstrap_tenant_id", "real-bank-tenant")
    with pytest.raises(RuntimeError, match="requires BOOTSTRAP_TENANT_ID"):
        seed_demo()
