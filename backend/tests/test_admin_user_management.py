import pytest
from pydantic import ValidationError

from app.routers.admin_users import UserCreateIn, UserRolesIn


def test_user_create_defaults_to_employee_and_generates_password_server_side():
    data = UserCreateIn(email="new.user@example.com")
    assert str(data.email) == "new.user@example.com"
    assert data.roles == ["employee"]
    assert data.password is None


def test_user_create_accepts_multiple_existing_role_keys():
    data = UserCreateIn(
        email="analyst@example.com",
        roles=["risk_analyst", "fraud_analyst"],
        password="A-Strong-Temporary-Password-123!",
    )
    assert data.roles == ["risk_analyst", "fraud_analyst"]


@pytest.mark.parametrize("roles", [[], ["employee", "employee"]])
def test_user_role_payload_rejects_empty_or_duplicate_roles(roles):
    with pytest.raises(ValidationError):
        UserRolesIn(roles=roles)


def test_user_create_rejects_weak_admin_supplied_password():
    with pytest.raises(ValidationError):
        UserCreateIn(email="new.user@example.com", password="short")
