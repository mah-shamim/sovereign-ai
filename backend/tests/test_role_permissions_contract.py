import pytest
from pydantic import ValidationError

from app.routers.admin_users import RoleCreateIn, RolePermissionsIn, RoleUpdateIn


def test_role_permission_payload_rejects_wildcard_grants():
    with pytest.raises(ValidationError):
        RolePermissionsIn(permission_keys=["banking.read", "*"])


def test_role_permission_payload_rejects_duplicate_keys():
    with pytest.raises(ValidationError):
        RolePermissionsIn(permission_keys=["banking.read", "banking.read"])


def test_role_permission_payload_accepts_explicit_operation_grants():
    payload = RolePermissionsIn(permission_keys=[
        "banking.read", "banking.write", "risk.review",
    ])
    assert payload.permission_keys == [
        "banking.read", "banking.write", "risk.review",
    ]


def test_custom_role_payload_has_bounded_name_and_key():
    assert RoleCreateIn(name="Credit Reviewer", role_key="credit_reviewer").role_key == "credit_reviewer"
    with pytest.raises(ValidationError):
        RoleCreateIn(name="x", role_key="credit-reviewer")
    with pytest.raises(ValidationError):
        RoleUpdateIn(name=" ")
