"""Operator-controlled MFA encryption key rotation.

Dry-run is the default. Keep every old key configured until the report shows
zero legacy-v1 and non-active-v2 ciphertexts and backups have been verified.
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

    inspected = rotated = already_active = 0
    legacy_v1_before = 0
    non_active_v2_before = 0
    old_key_ids_before: dict[str, int] = {}

    for tenant_id in tenants:
        with db_session(str(tenant_id)) as db:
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
                    active_prefix = f"SMA2.{active_key_id}."
                    if value.startswith(active_prefix):
                        already_active += 1
                        continue

                    if value.startswith("SMA2."):
                        parts = value.split(".", 2)
                        if len(parts) != 3 or not parts[1]:
                            raise RuntimeError("Malformed versioned MFA ciphertext encountered")
                        old_key_ids_before[parts[1]] = old_key_ids_before.get(parts[1], 0) + 1
                        non_active_v2_before += 1
                    else:
                        legacy_v1_before += 1

                    # Decrypt during dry-run as well: this validates that every
                    # source key is present and every ciphertext is authentic.
                    plaintext = decrypt_mfa_secret(value)
                    replacement = encrypt_mfa_secret(plaintext)
                    if apply:
                        changes[column] = replacement
                        tenant_rotated += 1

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
                    str(tenant_id),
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
        "legacy_v1_remaining_before_rotation": legacy_v1_before,
        "non_active_v2_remaining_before_rotation": non_active_v2_before,
        "old_key_ids_remaining_before_rotation": old_key_ids_before,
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
