import pytest
from types import SimpleNamespace

from app.scripts import seed_demo


def test_demo_seed_refuses_production(monkeypatch):
    monkeypatch.setattr(seed_demo, "settings", SimpleNamespace(
        environment="production", bootstrap_tenant_id="sovereign-demo-bank"
    ))
    with pytest.raises(RuntimeError, match="disabled in production"):
        seed_demo.seed_demo()


def test_demo_seed_refuses_non_demo_tenant(monkeypatch):
    monkeypatch.setattr(seed_demo, "settings", SimpleNamespace(
        environment="development", bootstrap_tenant_id="real-bank-tenant"
    ))
    with pytest.raises(RuntimeError, match="requires BOOTSTRAP_TENANT_ID"):
        seed_demo.seed_demo()
