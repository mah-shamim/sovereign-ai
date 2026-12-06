import io
import os

import pytest
from cryptography.exceptions import InvalidTag

from app.scripts.database_backup import decrypt_stream, encrypt_stream, _key, _pg_dump_environment


def test_database_backup_stream_round_trip_and_authentication():
    key = os.urandom(32)
    original = (b"synthetic-bank-ledger-backup-" * 100000) + os.urandom(37)
    encrypted = io.BytesIO()
    digest, size = encrypt_stream(io.BytesIO(original), encrypted, key)
    assert size == len(original)
    encrypted.seek(0)
    restored = io.BytesIO()
    restored_digest, restored_size = decrypt_stream(encrypted, restored, key)
    assert restored.getvalue() == original
    assert restored_digest == digest
    assert restored_size == size


def test_database_backup_rejects_tampered_ciphertext():
    encrypted = io.BytesIO()
    encrypt_stream(io.BytesIO(b"synthetic backup"), encrypted, b"k" * 32)
    raw = bytearray(encrypted.getvalue())
    raw[20] ^= 1
    with pytest.raises(InvalidTag):
        decrypt_stream(io.BytesIO(raw), io.BytesIO(), b"k" * 32)


def test_database_backup_rejects_invalid_envelope_and_key():
    with pytest.raises(ValueError, match="Invalid database backup envelope"):
        decrypt_stream(io.BytesIO(b"bad"), io.BytesIO(), b"k" * 32)
    with pytest.raises(RuntimeError, match="base64-encoded 32 bytes"):
        _key("not-base64")


def test_pg_dump_uses_environment_for_password_not_command_line():
    command, env = _pg_dump_environment("postgresql+psycopg://backup-user:p%40ss@db:5432/sovereign?sslmode=require")
    assert "p@ss" not in " ".join(command)
    assert env["PGPASSWORD"] == "p@ss"
    assert env["PGSSLMODE"] == "require"
    assert command[0] == "pg_dump"


def test_backup_role_provisioning_is_read_only_and_non_superuser():
    from pathlib import Path

    sql = (Path(__file__).parents[1] / "app" / "scripts" / "provision_backup_role.sql").read_text()
    normalized = " ".join(sql.lower().split())
    assert "nosuperuser" in normalized
    assert "nocreatedb" in normalized and "nocreaterole" in normalized
    assert "bypassrls" in normalized
    assert "grant select on all tables" in normalized
    assert "grant select on all sequences" in normalized
    assert "grant insert" not in normalized
    assert "grant update" not in normalized
    assert "grant delete" not in normalized
    assert "\\getenv backup_password backup_role_password" in normalized
    assert "alter default privileges for role" in normalized