import base64
import io
import os

import pytest
from cryptography.exceptions import InvalidTag

from app.scripts.database_backup import encrypt_stream
from app.scripts.database_restore_verify import pg_restore_target, restore_authenticated_archive


def test_restore_target_requires_explicit_isolated_database_name(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:secret@source-db:5432/sovereign")
    with pytest.raises(RuntimeError, match="end in _restore_test"):
        pg_restore_target("postgresql://restore:secret@restore-db:5432/sovereign")


def test_restore_target_must_use_a_separate_database_host(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:secret@db:5432/sovereign")
    with pytest.raises(RuntimeError, match="separate PostgreSQL host"):
        pg_restore_target("postgresql://restore:secret@db:5433/sovereign_restore_test")


def test_restore_target_keeps_password_out_of_process_arguments(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:secret@source-db:5432/sovereign")
    command, env, host, database = pg_restore_target(
        "postgresql://restore-user:p%40ss@restore-db:5544/sovereign_restore_test?sslmode=verify-full"
    )
    assert host == "restore-db"
    assert database == "sovereign_restore_test"
    assert "p@ss" not in " ".join(command)
    assert env["PGPASSWORD"] == "p@ss"
    assert env["PGSSLMODE"] == "verify-full"
    assert "--exit-on-error" in command
    assert "--clean" not in command
    assert "--create" not in command


def test_tampered_backup_is_rejected_before_pg_restore(monkeypatch):
    key = os.urandom(32)
    archive = io.BytesIO()
    encrypt_stream(io.BytesIO(b"synthetic database archive"), archive, key)
    damaged = bytearray(archive.getvalue())
    damaged[20] ^= 0x01
    monkeypatch.setenv("DATABASE_BACKUP_ENCRYPTION_KEY", base64.b64encode(key).decode())
    monkeypatch.setenv("DATABASE_URL", "postgresql://app:secret@source-db:5432/sovereign")

    def forbidden_process(*args, **kwargs):
        raise AssertionError("pg_restore must not run for an unauthenticated archive")

    monkeypatch.setattr("app.scripts.database_restore_verify.subprocess.Popen", forbidden_process)
    with pytest.raises(InvalidTag):
        restore_authenticated_archive(io.BytesIO(damaged), "postgresql://restore:secret@restore-db:5432/demo_restore_test")
