"""Tenant-scoped user lifecycle and role assignment for institution administrators."""
from uuid import uuid4
import secrets

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.audit import audit_event
from app.core.db import db_session
from app.core.security import hash_password, require_permissions

router = APIRouter(prefix="/admin", tags=["user administration"])
ELEVATED_ROLES = {"platform_admin", "institution_admin"}


class UserCreateIn(BaseModel):
    email: EmailStr
    roles: list[str] = Field(default_factory=lambda: ["employee"], min_length=1, max_length=6)
    password: str | None = Field(default=None, min_length=16, max_length=200)

    @field_validator("roles")
    @classmethod
    def unique_roles(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("roles must not contain duplicates")
        return values


class UserRolesIn(BaseModel):
    roles: list[str] = Field(min_length=1, max_length=6)

    @field_validator("roles")
    @classmethod
    def unique_roles(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("roles must not contain duplicates")
        return values


class UserStatusIn(BaseModel):
    active: bool


def _is_platform_admin(actor: dict) -> bool:
    # Tenant-wide wildcard access must not confer platform-level role-grant authority.
    return actor.get("role") == "platform_admin"


def _resolve_roles(db, tenant: str, role_keys: list[str], actor: dict) -> list[dict]:
    if not role_keys:
        raise HTTPException(422, "At least one role is required")
    if not _is_platform_admin(actor) and ELEVATED_ROLES.intersection(role_keys):
        raise HTTPException(403, "Only a platform administrator can grant administrator roles")
    rows = db.execute(text("""
        SELECT id, role_key, name FROM roles
        WHERE (tenant_id IS NULL OR tenant_id=:tenant)
          AND role_key = ANY(CAST(:keys AS varchar[]))
        ORDER BY role_key
    """), {"tenant": tenant, "keys": role_keys}).mappings().all()
    by_key = {row["role_key"]: dict(row) for row in rows}
    missing = sorted(set(role_keys) - set(by_key))
    if missing:
        raise HTTPException(422, "Unknown role key(s): " + ", ".join(missing))
    return [by_key[key] for key in role_keys]


def _replace_user_roles(db, tenant: str, user_id: str, roles: list[dict]) -> None:
    db.execute(text("DELETE FROM user_roles WHERE user_id=:user AND tenant_id=:tenant"),
               {"user": user_id, "tenant": tenant})
    for role in roles:
        db.execute(text("""
            INSERT INTO user_roles(user_id,role_id,tenant_id)
            VALUES (:user,:role,:tenant)
        """), {"user": user_id, "role": role["id"], "tenant": tenant})
    db.execute(text("""
        UPDATE users SET role=:primary
        WHERE id=:user AND tenant_id=:tenant
    """), {"primary": roles[0]["role_key"], "user": user_id, "tenant": tenant})


def _protect_elevated_account(db, tenant: str, target_id: str, actor: dict) -> None:
    elevated = db.execute(text("""
        SELECT EXISTS (
          SELECT 1 FROM users u
          WHERE u.id=:user AND u.tenant_id=:tenant
            AND (
              u.role = ANY(CAST(:elevated AS varchar[]))
              OR EXISTS (
                SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                WHERE ur.user_id=u.id AND ur.tenant_id=u.tenant_id
                  AND r.role_key = ANY(CAST(:elevated AS varchar[]))
              )
            )
        )
    """), {"user": target_id, "tenant": tenant,
           "elevated": list(ELEVATED_ROLES)}).scalar_one()
    if elevated and not _is_platform_admin(actor):
        raise HTTPException(403, "Only a platform administrator can manage an administrator account")


def _protect_last_platform_admin(db, tenant: str, target_id: str, actor: dict) -> None:
    # Serialize administrator demotions/deactivations to prevent concurrent last-admin removal.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:tenant))"), {"tenant": tenant})
    target_has_admin = db.execute(text("""
        SELECT EXISTS (
          SELECT 1 FROM users u
          WHERE u.id=:user AND u.tenant_id=:tenant
            AND (
              u.role='platform_admin'
              OR EXISTS (
                SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
                WHERE ur.user_id=u.id AND ur.tenant_id=u.tenant_id
                  AND r.role_key='platform_admin'
              )
            )
        )
    """), {"user": target_id, "tenant": tenant}).scalar_one()
    if not target_has_admin:
        return
    if not _is_platform_admin(actor):
        raise HTTPException(403, "Only a platform administrator can change a platform administrator")
    remaining = db.execute(text("""
        SELECT count(DISTINCT u.id)
        FROM users u
        WHERE u.tenant_id=:tenant AND u.active=true AND u.id<>:target
          AND (
            u.role='platform_admin'
            OR EXISTS (
              SELECT 1 FROM user_roles ur JOIN roles r ON r.id=ur.role_id
              WHERE ur.user_id=u.id AND ur.tenant_id=u.tenant_id
                AND r.role_key='platform_admin'
            )
          )
    """), {"tenant": tenant, "target": target_id}).scalar_one()
    if remaining < 1:
        raise HTTPException(409, "The last active platform administrator cannot be removed or disabled")

@router.get("/roles")
def list_assignable_roles(user=Depends(require_permissions("users.manage"))):
    with db_session(user["tenant"]) as db:
        rows = db.execute(text("""
            SELECT role_key,name,is_system FROM roles
            WHERE tenant_id IS NULL OR tenant_id=:tenant
            ORDER BY name
        """), {"tenant": user["tenant"]}).mappings().all()
    if not _is_platform_admin(user):
        rows = [row for row in rows if row["role_key"] not in ELEVATED_ROLES]
    return {"items": [dict(row) for row in rows]}


@router.get("/users")
def list_users(user=Depends(require_permissions("users.manage"))):
    with db_session(user["tenant"]) as db:
        rows = db.execute(text("""
            SELECT u.id,u.email,u.role,u.active,u.created_at,
                   COALESCE(array_agg(r.role_key ORDER BY r.role_key)
                     FILTER (WHERE r.role_key IS NOT NULL), ARRAY[]::varchar[]) AS roles
            FROM users u
            LEFT JOIN user_roles ur ON ur.user_id=u.id AND ur.tenant_id=u.tenant_id
            LEFT JOIN roles r ON r.id=ur.role_id
            WHERE u.tenant_id=:tenant
            GROUP BY u.id
            ORDER BY u.created_at DESC,u.email
            LIMIT 500
        """), {"tenant": user["tenant"]}).mappings().all()
    return {"items": [dict(row) for row in rows]}


@router.post("/users", status_code=201)
def create_user(data: UserCreateIn, user=Depends(require_permissions("users.manage"))):
    temporary_password = data.password or secrets.token_urlsafe(24)
    user_id = str(uuid4())
    try:
        with db_session(user["tenant"]) as db:
            roles = _resolve_roles(db, user["tenant"], data.roles, user)
            db.execute(text("""
                INSERT INTO users(id,email,password_hash,role,tenant_id,active)
                VALUES (:id,:email,:password,:role,:tenant,true)
            """), {"id": user_id, "email": str(data.email).lower(),
                   "password": hash_password(temporary_password),
                   "role": roles[0]["role_key"], "tenant": user["tenant"]})
            _replace_user_roles(db, user["tenant"], user_id, roles)
            audit_event("iam.user.created", user["sub"], user["tenant"],
                        {"user_id": user_id, "email": str(data.email).lower(),
                         "roles": [role["role_key"] for role in roles],
                         "generated_password": data.password is None}, db=db)
    except IntegrityError as exc:
        raise HTTPException(409, "An account with this email already exists") from exc
    response = {"id": user_id, "email": str(data.email).lower(),
                "roles": [role["role_key"] for role in roles], "active": True}
    if data.password is None:
        response["temporary_password"] = temporary_password
        response["password_notice"] = "Shown once. Copy it now and deliver it securely."
    return response


@router.put("/users/{user_id}/roles")
def update_user_roles(user_id: str, data: UserRolesIn,
                      user=Depends(require_permissions("users.manage"))):
    if user_id == user["sub"]:
        raise HTTPException(409, "You cannot change your own roles")
    with db_session(user["tenant"]) as db:
        target = db.execute(text("""
            SELECT id,email FROM users WHERE id=:id AND tenant_id=:tenant FOR UPDATE
        """), {"id": user_id, "tenant": user["tenant"]}).mappings().first()
        if not target:
            raise HTTPException(404, "User not found")
        _protect_elevated_account(db, user["tenant"], user_id, user)
        roles = _resolve_roles(db, user["tenant"], data.roles, user)
        if "platform_admin" not in data.roles:
            _protect_last_platform_admin(db, user["tenant"], user_id, user)
        _replace_user_roles(db, user["tenant"], user_id, roles)
        db.execute(text("""
            UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
            WHERE user_id=:user AND tenant_id=:tenant
        """), {"user": user_id, "tenant": user["tenant"]})
        audit_event("iam.user.roles_changed", user["sub"], user["tenant"],
                    {"user_id": user_id, "email": target["email"],
                     "roles": [role["role_key"] for role in roles],
                     "sessions_revoked": True}, db=db)
    return {"id": user_id, "roles": [role["role_key"] for role in roles],
            "message": "Roles updated. The user must sign in again."}


@router.patch("/users/{user_id}/status")
def update_user_status(user_id: str, data: UserStatusIn,
                       user=Depends(require_permissions("users.manage"))):
    if user_id == user["sub"]:
        raise HTTPException(409, "You cannot deactivate your own account")
    with db_session(user["tenant"]) as db:
        target = db.execute(text("""
            SELECT id,email,active FROM users
            WHERE id=:id AND tenant_id=:tenant FOR UPDATE
        """), {"id": user_id, "tenant": user["tenant"]}).mappings().first()
        if not target:
            raise HTTPException(404, "User not found")
        _protect_elevated_account(db, user["tenant"], user_id, user)
        if target["active"] and not data.active:
            _protect_last_platform_admin(db, user["tenant"], user_id, user)
        db.execute(text("""
            UPDATE users SET active=:active WHERE id=:id AND tenant_id=:tenant
        """), {"active": data.active, "id": user_id, "tenant": user["tenant"]})
        if not data.active:
            db.execute(text("""
                UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
                WHERE user_id=:user AND tenant_id=:tenant
            """), {"user": user_id, "tenant": user["tenant"]})
        audit_event("iam.user.status_changed", user["sub"], user["tenant"],
                    {"user_id": user_id, "email": target["email"],
                     "active": data.active, "sessions_revoked": not data.active}, db=db)
    return {"id": user_id, "active": data.active}


@router.post("/users/{user_id}/reset-password")
def reset_user_password(user_id: str, user=Depends(require_permissions("users.manage"))):
    temporary_password = secrets.token_urlsafe(24)
    with db_session(user["tenant"]) as db:
        target = db.execute(text("""
            SELECT id,email FROM users WHERE id=:id AND tenant_id=:tenant FOR UPDATE
        """), {"id": user_id, "tenant": user["tenant"]}).mappings().first()
        if not target:
            raise HTTPException(404, "User not found")
        _protect_elevated_account(db, user["tenant"], user_id, user)
        db.execute(text("""
            UPDATE users SET password_hash=:password
            WHERE id=:id AND tenant_id=:tenant
        """), {"password": hash_password(temporary_password),
               "id": user_id, "tenant": user["tenant"]})
        db.execute(text("""
            UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
            WHERE user_id=:user AND tenant_id=:tenant
        """), {"user": user_id, "tenant": user["tenant"]})
        audit_event("iam.user.password_reset_by_admin", user["sub"], user["tenant"],
                    {"user_id": user_id, "email": target["email"],
                     "sessions_revoked": True}, db=db)
    return {"id": user_id, "temporary_password": temporary_password,
            "password_notice": "Shown once. Copy it now and deliver it securely."}


# Role catalogue and permission administration. Only tenant-owned custom roles are
# mutable: editing a shared/system role would silently change access in other tenants.
import re


class RoleCreateIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    role_key: str | None = Field(default=None, min_length=2, max_length=64)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("name must contain at least two non-space characters")
        return value


class RoleUpdateIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("name must contain at least two non-space characters")
        return value


class RolePermissionsIn(BaseModel):
    permission_keys: list[str] = Field(max_length=250)

    @field_validator("permission_keys")
    @classmethod
    def unique_permission_keys(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("permission_keys must not contain duplicates")
        if "*" in values:
            raise ValueError("Wildcard permissions cannot be assigned")
        return values


def _editable_role(db, tenant: str, role_key: str):
    role = db.execute(text("""
        SELECT id,role_key,name,is_system,tenant_id
        FROM roles
        WHERE role_key=:key AND tenant_id=:tenant
        FOR UPDATE
    """), {"key": role_key, "tenant": tenant}).mappings().first()
    if not role:
        raise HTTPException(404, "Tenant custom role not found")
    if role["is_system"]:
        raise HTTPException(403, "System roles are read-only; create a custom role instead")
    return role


@router.post("/roles", status_code=201)
def create_custom_role(data: RoleCreateIn, user=Depends(require_permissions("users.manage"))):
    raw_key = data.role_key or re.sub(r"[^a-z0-9]+", "_", data.name.lower()).strip("_")
    if not re.fullmatch(r"[a-z][a-z0-9_]{1,63}", raw_key):
        raise HTTPException(422, "role_key must use lowercase letters, numbers and underscores")
    if raw_key in ELEVATED_ROLES or raw_key == "platform_admin":
        raise HTTPException(403, "Reserved role key")
    role_id = str(uuid4())
    try:
        with db_session(user["tenant"]) as db:
            db.execute(text("""
                INSERT INTO roles(id,role_key,name,is_system,tenant_id)
                VALUES (:id,:key,:name,false,:tenant)
            """), {"id": role_id, "key": raw_key, "name": data.name.strip(),
                   "tenant": user["tenant"]})
            audit_event("iam.role.created", user["sub"], user["tenant"],
                        {"role_key": raw_key, "name": data.name.strip()}, db=db)
    except IntegrityError as exc:
        raise HTTPException(409, "Role key already exists") from exc
    return {"id": role_id, "role_key": raw_key, "name": data.name.strip(),
            "is_system": False, "permission_keys": []}


@router.patch("/roles/{role_key}")
def update_custom_role(role_key: str, data: RoleUpdateIn,
                       user=Depends(require_permissions("users.manage"))):
    with db_session(user["tenant"]) as db:
        role = _editable_role(db, user["tenant"], role_key)
        db.execute(text("UPDATE roles SET name=:name WHERE id=:id AND tenant_id=:tenant"),
                   {"name": data.name.strip(), "id": role["id"], "tenant": user["tenant"]})
        audit_event("iam.role.updated", user["sub"], user["tenant"],
                    {"role_key": role_key, "name": data.name.strip()}, db=db)
    return {"role_key": role_key, "name": data.name.strip()}


@router.delete("/roles/{role_key}")
def delete_custom_role(role_key: str, user=Depends(require_permissions("users.manage"))):
    with db_session(user["tenant"]) as db:
        role = _editable_role(db, user["tenant"], role_key)
        assigned = db.execute(text("""
            SELECT count(*) FROM user_roles
            WHERE role_id=:role AND tenant_id=:tenant
        """), {"role": role["id"], "tenant": user["tenant"]}).scalar_one()
        if assigned:
            raise HTTPException(409, "Role is assigned to users; reassign them before deletion")
        db.execute(text("DELETE FROM role_permissions WHERE role_id=:role"),
                   {"role": role["id"]})
        db.execute(text("DELETE FROM roles WHERE id=:role AND tenant_id=:tenant"),
                   {"role": role["id"], "tenant": user["tenant"]})
        audit_event("iam.role.deleted", user["sub"], user["tenant"],
                    {"role_key": role_key}, db=db)
    return {"role_key": role_key, "deleted": True}


@router.get("/permissions")
def list_permission_catalog(user=Depends(require_permissions("users.manage"))):
    with db_session(user["tenant"]) as db:
        rows = db.execute(text("""
            SELECT permission_key
            FROM permissions
            ORDER BY permission_key
        """)).scalars().all()
    return {"items": list(rows)}


@router.get("/roles/{role_key}/permissions")
def get_role_permissions(role_key: str, user=Depends(require_permissions("users.manage"))):
    with db_session(user["tenant"]) as db:
        role = db.execute(text("""
            SELECT id,role_key,is_system,tenant_id FROM roles
            WHERE role_key=:key AND (tenant_id IS NULL OR tenant_id=:tenant)
        """), {"key": role_key, "tenant": user["tenant"]}).mappings().first()
        if not role:
            raise HTTPException(404, "Role not found")
        rows = db.execute(text("""
            SELECT p.permission_key
            FROM role_permissions rp JOIN permissions p ON p.id=rp.permission_id
            WHERE rp.role_id=:role
            ORDER BY p.permission_key
        """), {"role": role["id"]}).scalars().all()
    return {"role_key": role_key, "permission_keys": list(rows),
            "read_only": role["is_system"] or role["tenant_id"] is None}


@router.put("/roles/{role_key}/permissions")
def replace_role_permissions(role_key: str, data: RolePermissionsIn,
                              user=Depends(require_permissions("users.manage"))):
    sensitive = {"users.manage", "platform.admin", "tenants.manage", "roles.manage"}
    if not _is_platform_admin(user) and sensitive.intersection(data.permission_keys):
        raise HTTPException(403, "Only a platform administrator can grant privileged IAM permissions")
    with db_session(user["tenant"]) as db:
        role = _editable_role(db, user["tenant"], role_key)
        rows = db.execute(text("""
            SELECT id,permission_key FROM permissions
            WHERE permission_key = ANY(CAST(:keys AS varchar[]))
        """), {"keys": data.permission_keys}).mappings().all()
        by_key = {row["permission_key"]: row["id"] for row in rows}
        missing = sorted(set(data.permission_keys) - set(by_key))
        if missing:
            raise HTTPException(422, "Unknown permission key(s): " + ", ".join(missing))
        db.execute(text("DELETE FROM role_permissions WHERE role_id=:role"),
                   {"role": role["id"]})
        for permission_key in data.permission_keys:
            db.execute(text("""
                INSERT INTO role_permissions(role_id,permission_id)
                VALUES (:role,:permission)
            """), {"role": role["id"], "permission": by_key[permission_key]})
        audit_event("iam.role.permissions_changed", user["sub"], user["tenant"],
                    {"role_key": role_key, "permission_keys": sorted(data.permission_keys)},
                    db=db)
    return {"role_key": role_key, "permission_keys": sorted(data.permission_keys),
            "message": "Role permissions updated. Assigned users must sign in again."}
