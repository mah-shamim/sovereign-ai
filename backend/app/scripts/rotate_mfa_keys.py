"""Operator-controlled MFA encryption key rotation.

Dry-run is the default. Keep legacy keys configured until the report shows
zero legacy ciphertexts and every tenant has been verified.
"""
import argparse
from sqlalchemy import text

from app.core.audit import audit_event
from app.core.db import db_session
from app.core.security import decrypt_mfa_secret, encrypt_mfa_secret, _mfa_keyring


def rotate(apply: bool = False) -> dict:
    _keys, active_key_id = _mfa_keyring()
    with db_session() as db:
        tenants = db.execute(text("SELECT id FROM tenants ORDER BY id")).scalars().all()

    inspected = rotated = already_active = legacy_remaining = 0
    for tenant_id in tenants:
        with db_session(tenant_id) as db:
            rows = db.execute(text("""
                SELECT id,mfa_secret,mfa_pending_secret
                FROM users
                WHERE tenant_id=:tenant
                  AND (mfa_secret IS NOT NULL OR mfa_pending_secret IS NOT NULL)
                ORDER BY id
            """), {"tenant": tenant_id}).mappings().all()

            tenant_rotated = 0
            for row in rows:
                changes = {}
                for column in ("mfa_secret", "mfa_pending_secret"):
                    value = row[column]
                    if not value:
                        continue
                    inspected += 1
                    if value.startswith(f"SMA2.{active_key_id}."):
                        already_active += 1
                        continue
                    plaintext = decrypt_mfa_secret(value)
                    replacement = encrypt_mfa_secret(plaintext)
                    if apply:
                        changes[column] = replacement
                        tenant_rotated += 1
                    if not value.startswith("SMA2."):
                        legacy_remaining += 1

                if apply and changes:
                    db.execute(text("""
                        UPDATE users
                        SET mfa_secret=COALESCE(:mfa_secret,mfa_secret),
                            mfa_pending_secret=COALESCE(:pending,mfa_pending_secret)
                        WHERE id=:id AND tenant_id=:tenant
                    """), {
                        "mfa_secret": changes.get("mfa_secret"),
                        "pending": changes.get("mfa_pending_secret"),
                        "id": row["id"], "tenant": tenant_id,
                    })
            if apply and tenant_rotated:
                audit_event(
                    "auth.mfa.encryption_keys_rotated",
                    "system:mfa-key-rotation",
                    tenant_id,
                    {"secrets_rotated": tenant_rotated, "active_key_id": active_key_id},
                    db=db,
                )
                rotated += tenant_rotated

    return {
        "mode": "apply" if apply else "dry-run",
        "active_key_id": active_key_id,
        "secrets_inspected": inspected,
        "secrets_rotated": rotated,
        "already_active": already_active,
        "legacy_remaining_before_rotation": legacy_remaining,
        "database_changed": bool(apply and rotated),
        "old_keys_removed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true",
                        help="Re-encrypt MFA secrets. Without this flag, read-only verification only.")
    args = parser.parse_args()
    print(rotate(apply=args.apply))


if __name__ == "__main__":
    main()
