import pytest
from pydantic import ValidationError
from types import SimpleNamespace

from app.models import LoginIn
from app.scripts import migrate_demo_emails


def test_login_accepts_demo_email_and_password_meeting_minimum():
    payload = LoginIn(email="admin@example.com", password="P@ssw0rd1234")
    assert str(payload.email) == "admin@example.com"


@pytest.mark.parametrize("email", ["admin@example.local", "not-an-email"])
def test_login_rejects_non_deliverable_or_invalid_email(email):
    with pytest.raises(ValidationError):
        LoginIn(email=email, password="P@ssw0rd1234")


def test_login_rejects_password_shorter_than_twelve_characters():
    with pytest.raises(ValidationError):
        LoginIn(email="admin@example.com", password="P@ssw0rd")


def test_demo_migration_requires_nonproduction_tenant_and_strong_password(monkeypatch):
    monkeypatch.setattr(migrate_demo_emails, "settings", SimpleNamespace(
        environment="development",
        bootstrap_tenant_id="sovereign-demo-bank",
        bootstrap_admin_email="admin@example.com",
        bootstrap_admin_password="StrongDemoPass123!",
    ))
    assert migrate_demo_emails.validate_config() == (
        "sovereign-demo-bank", "admin@example.com"
    )


def test_demo_migration_refuses_production(monkeypatch):
    monkeypatch.setattr(migrate_demo_emails, "settings", SimpleNamespace(
        environment="production",
        bootstrap_tenant_id="sovereign-demo-bank",
        bootstrap_admin_email="admin@example.com",
        bootstrap_admin_password="StrongDemoPass123!",
    ))
    with pytest.raises(RuntimeError, match="disabled in production"):
        migrate_demo_emails.validate_config()
