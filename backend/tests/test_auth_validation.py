import pytest
from pydantic import ValidationError

from app.models import LoginIn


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
