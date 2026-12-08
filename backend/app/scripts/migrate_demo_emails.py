"""One-time, idempotent migration for legacy synthetic demo login emails.

Run before restarting the API with the new BOOTSTRAP_ADMIN_EMAIL. This script
only touches users in the configured synthetic Sovereign Demo Bank tenant.
It never prints credentials or deletes users.
"""
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import text

from app.core.config import settings
from app.core.db import db_session
from app.core.security import hash_password

LEGACY_EMAILS = {
    "admin@example.local": "admin",
    "risk.analyst@sovereigndemo.local": "risk_analyst",
    "fraud.analyst@sovereigndemo.local": "fraud_analyst",
    "compliance.officer@sovereigndemo.local": "compliance_officer",
}


def validate_config() -> tuple[str, str]:
    if settings.environment == "production":
        raise RuntimeError("Demo email migration is disabled in production")
    if settings.bootstrap_tenant_id != "sovereign-demo-bank":
        raise RuntimeError("Migration requires BOOTSTRAP_TENANT_ID=sovereign-demo-bank")
    target = str(TypeAdapter(EmailStr).validate_python(settings.bootstrap_admin_email))
    if len(settings.bootstrap_admin_password) < 12:
        raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must contain at least 12 characters")
    if target.lower() != "admin@example.com":
        raise RuntimeError("Set BOOTSTRAP_ADMIN_EMAIL=admin@example.com before migration")
    return settings.bootstrap_tenant_id, target


def migrate_demo_emails() -> dict:
    tenant_id, admin_email = validate_config()
    mapping = dict(LEGACY_EMAILS)
    mapping["admin@example.local"] = "admin"

    migrated = 0
    with db_session(auth_lookup=True) as db:
        for old_email, account_kind in mapping.items():
            new_email = admin_email if account_kind == "admin" else {
                "risk_analyst": "risk.analyst@example.com",
                "fraud_analyst": "fraud.analyst@example.com",
                "compliance_officer": "compliance.officer@example.com",
            }[account_kind]
            # Email is globally unique, so inspect both addresses before updating.
            rows = db.execute(text("""
                SELECT id, lower(email) AS email, tenant_id
                FROM users
                WHERE lower(email) IN (:old_email, :new_email)
                FOR UPDATE
            """), {"old_email": old_email, "new_email": new_email}).mappings().all()
            old_row = next((row for row in rows if row["email"] == old_email), None)
            new_row = next((row for row in rows if row["email"] == new_email), None)
            for row in (old_row, new_row):
                if row and row["tenant_id"] != tenant_id:
                    raise RuntimeError(f"Refusing to modify an account outside {tenant_id}")
            if old_row and new_row and old_row["id"] != new_row["id"]:
                raise RuntimeError(f"Email migration conflict for {account_kind}: both old and new users exist")
            row = old_row or new_row
            if not row:
                raise RuntimeError(f"Missing demo account for {account_kind}; run demo seed after admin migration")
            if old_row:
                if account_kind == "admin":
                    db.execute(text("""
                        UPDATE users SET email=:email, password_hash=:password
                        WHERE id=:id AND tenant_id=:tenant
                    """), {"email": new_email, "password": hash_password(settings.bootstrap_admin_password),
                           "id": row["id"], "tenant": tenant_id})
                else:
                    db.execute(text("""
                        UPDATE users SET email=:email WHERE id=:id AND tenant_id=:tenant
                    """), {"email": new_email, "id": row["id"], "tenant": tenant_id})
                migrated += 1
            elif account_kind == "admin":
                # Idempotent rerun also synchronizes the admin password with .env.demo.
                db.execute(text("""
                    UPDATE users SET password_hash=:password
                    WHERE id=:id AND tenant_id=:tenant
                """), {"password": hash_password(settings.bootstrap_admin_password),
                       "id": row["id"], "tenant": tenant_id})
    return {"tenant_id": tenant_id, "accounts_migrated": migrated, "status": "ok"}


if __name__ == "__main__":
    print(migrate_demo_emails())
