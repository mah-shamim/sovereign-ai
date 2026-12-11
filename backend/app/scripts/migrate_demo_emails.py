"""Idempotently migrate legacy synthetic demo login emails and admin password.

Run after PostgreSQL migrations and before starting/restarting the API. This
script only changes the configured synthetic demo tenant and never deletes data.
"""
from pydantic import EmailStr, TypeAdapter
from uuid import uuid4
from sqlalchemy import text

from app.core.config import settings
from app.core.db import db_session
from app.core.security import hash_password

LEGACY_USERS = {
    "admin@example.local": "admin@example.com",
    "risk.analyst@sovereigndemo.local": "risk.analyst@example.com",
    "fraud.analyst@sovereigndemo.local": "fraud.analyst@example.com",
    "compliance.officer@sovereigndemo.local": "compliance.officer@example.com",
}


def validate_config() -> tuple[str, str]:
    if settings.environment == "production":
        raise RuntimeError("Demo email migration is disabled in production")
    if settings.bootstrap_tenant_id not in {"sovereign-demo-bank", "demo-bank"}:
        raise RuntimeError("Migration requires a supported non-production demo tenant id")
    target = str(TypeAdapter(EmailStr).validate_python(settings.bootstrap_admin_email))
    if len(settings.bootstrap_admin_password) < 12:
        raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must contain at least 12 characters")
    if target.lower() != "admin@example.com":
        raise RuntimeError("Set BOOTSTRAP_ADMIN_EMAIL=admin@example.com before migration")
    return settings.bootstrap_tenant_id, target


def migrate_demo_emails() -> dict:
    tenant_id, admin_email = validate_config()
    mapping = dict(LEGACY_USERS)
    mapping["admin@example.local"] = admin_email
    migrated = 0

    # Ensure the synthetic tenant exists before applying tenant-scoped updates.
    with db_session() as db:
        db.execute(text("""
            INSERT INTO tenants(id, name)
            VALUES (:tenant, 'Sovereign Demo Bank (Synthetic)')
            ON CONFLICT (id) DO NOTHING
        """), {"tenant": tenant_id})

    with db_session(auth_lookup=True) as db:
        # Resolve every legacy/current identity globally first, while the narrowly
        # scoped pre-auth lookup exception is active. No writes occur in this phase.
        resolved = {}
        for old_email, new_email in mapping.items():
            kind = "admin" if old_email == "admin@example.local" else "demo analyst"
            rows = db.execute(text("""
                SELECT id, lower(email) AS email, tenant_id
                FROM users
                WHERE lower(email) IN (:old_email, :new_email)
                FOR UPDATE
            """), {"old_email": old_email, "new_email": new_email}).mappings().all()
            old_row = next((dict(row) for row in rows if row["email"] == old_email), None)
            new_row = next((dict(row) for row in rows if row["email"] == new_email), None)
            for row in (old_row, new_row):
                if row and row["tenant_id"] != tenant_id:
                    raise RuntimeError(f"Refusing to modify {kind} outside configured demo tenant")
            if old_row and new_row and old_row["id"] != new_row["id"]:
                raise RuntimeError(f"Email migration conflict: both legacy and target {kind} accounts exist")
            resolved[old_email] = (old_row, new_row)

        # Switch from cross-tenant read-only lookup to the one configured tenant
        # before any insert/update so FORCE RLS WITH CHECK remains enforced.
        db.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"),
                   {"tenant": tenant_id})
        db.execute(text("SELECT set_config('app.auth_lookup', 'false', true)"))

        for old_email, new_email in mapping.items():
            old_row, new_row = resolved[old_email]
            row = old_row or new_row

            if old_email == "admin@example.local" and row is None:
                user_id = str(uuid4())
                role_id = db.execute(text("""
                    SELECT id FROM roles
                    WHERE role_key='platform_admin' AND tenant_id IS NULL
                """)).scalar_one()
                db.execute(text("""
                    INSERT INTO users(id,email,password_hash,role,tenant_id,active)
                    VALUES (:id,:email,:password,'platform_admin',:tenant,true)
                """), {"id": user_id, "email": admin_email,
                       "password": hash_password(settings.bootstrap_admin_password),
                       "tenant": tenant_id})
                db.execute(text("""
                    INSERT INTO user_roles(user_id,role_id,tenant_id)
                    VALUES (:user,:role,:tenant) ON CONFLICT DO NOTHING
                """), {"user": user_id, "role": role_id, "tenant": tenant_id})
                migrated += 1
                continue

            # Role accounts may not exist yet when an earlier seed stopped before writes.
            if row is None:
                continue
            if old_row:
                if old_email == "admin@example.local":
                    db.execute(text("""
                        UPDATE users SET email=:email, password_hash=:password
                        WHERE id=:id AND tenant_id=:tenant
                    """), {"email": new_email,
                           "password": hash_password(settings.bootstrap_admin_password),
                           "id": row["id"], "tenant": tenant_id})
                else:
                    db.execute(text("""
                        UPDATE users SET email=:email WHERE id=:id AND tenant_id=:tenant
                    """), {"email": new_email, "id": row["id"], "tenant": tenant_id})
                migrated += 1
            elif old_email == "admin@example.local":
                # Reruns also synchronize the admin hash to the password in .env.demo.
                db.execute(text("""
                    UPDATE users SET password_hash=:password
                    WHERE id=:id AND tenant_id=:tenant
                """), {"password": hash_password(settings.bootstrap_admin_password),
                       "id": row["id"], "tenant": tenant_id})

    return {"tenant_id": tenant_id, "accounts_migrated": migrated, "status": "ok"}


if __name__ == "__main__":
    print(migrate_demo_emails())
