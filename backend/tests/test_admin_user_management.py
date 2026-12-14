import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routers.admin_users import (
    UserCreateIn, UserRolesIn, _resolve_roles, _protect_last_platform_admin,
)


class FakeRows:
    def __init__(self, rows):
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class FakeScalar:
    def __init__(self, value):
        self.value = value

    def scalar_one(self):
        return self.value


class FakeDb:
    def __init__(self, results):
        self.results = list(results)

    def execute(self, *_args, **_kwargs):
        return self.results.pop(0)


def test_user_create_defaults_to_employee_and_server_generated_password():
    data = UserCreateIn(email="new.user@example.com")
    assert str(data.email) == "new.user@example.com"
    assert data.roles == ["employee"]
    assert data.password is None


def test_user_create_accepts_multiple_roles_and_strong_password():
    data = UserCreateIn(
        email="analyst@example.com",
        roles=["risk_analyst", "fraud_analyst"],
        password="A-Strong-Temporary-Password-123!",
    )
    assert data.roles == ["risk_analyst", "fraud_analyst"]


@pytest.mark.parametrize("roles", [[], ["employee", "employee"]])
def test_role_payload_rejects_empty_or_duplicate_roles(roles):
    with pytest.raises(ValidationError):
        UserRolesIn(roles=roles)


def test_user_create_rejects_weak_admin_supplied_password():
    with pytest.raises(ValidationError):
        UserCreateIn(email="new.user@example.com", password="short")


def test_institution_admin_cannot_grant_elevated_roles():
    actor = {"role": "institution_admin", "permissions": {"users.manage"}}
    with pytest.raises(HTTPException) as exc:
        _resolve_roles(None, "tenant-a", ["platform_admin"], actor)
    assert exc.value.status_code == 403


def test_platform_admin_can_resolve_existing_system_role():
    actor = {"role": "platform_admin", "permissions": set()}
    db = FakeDb([FakeRows([{"id": "role-risk", "role_key": "risk_analyst", "name": "Risk Analyst"}])])
    roles = _resolve_roles(db, "tenant-a", ["risk_analyst"], actor)
    assert roles == [{"id": "role-risk", "role_key": "risk_analyst", "name": "Risk Analyst"}]


def test_last_active_platform_admin_cannot_be_removed():
    actor = {"role": "platform_admin", "permissions": set()}
    db = FakeDb([object(), FakeScalar(True), FakeScalar(0)])
    with pytest.raises(HTTPException) as exc:
        _protect_last_platform_admin(db, "tenant-a", "last-admin", actor)
    assert exc.value.status_code == 409


def test_institution_admin_cannot_manage_elevated_account():
    from app.routers.admin_users import _protect_elevated_account

    actor = {"role": "institution_admin", "permissions": {"users.manage"}}
    db = FakeDb([FakeScalar(True)])
    with pytest.raises(HTTPException) as exc:
        _protect_elevated_account(db, "tenant-a", "admin-id", actor)
    assert exc.value.status_code == 403


def test_institution_admin_wildcard_does_not_grant_platform_admin_authority():
    from app.routers.admin_users import _is_platform_admin

    actor = {"role": "institution_admin", "permissions": {"*"}}
    assert _is_platform_admin(actor) is False


def test_platform_admin_remains_platform_admin_with_wildcard():
    from app.routers.admin_users import _is_platform_admin

    actor = {"role": "platform_admin", "permissions": {"*"}}
    assert _is_platform_admin(actor) is True
