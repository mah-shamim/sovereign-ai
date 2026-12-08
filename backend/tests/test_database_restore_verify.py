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



def _restore_schema_payload():
    import json
    from app.scripts.database_restore_verify import REQUIRED_FORCE_RLS_TABLES, REQUIRED_RESTORE_TABLES
    return json.dumps({
        "migration_versions": ["0023_banker_stmt_ingest"],
        "tables": sorted(REQUIRED_RESTORE_TABLES),
        "rls": {name: {"enabled": True, "forced": True}
                for name in REQUIRED_FORCE_RLS_TABLES},
    })


def test_restore_schema_verifies_current_migration_head_tables_and_force_rls(monkeypatch):
    from types import SimpleNamespace
    from app.scripts import database_restore_verify as verify

    monkeypatch.setattr(verify, "expected_migration_heads", lambda: ["0023_banker_stmt_ingest"])
    monkeypatch.setattr(verify.subprocess, "run", lambda *args, **kwargs:
                        SimpleNamespace(returncode=0, stdout=_restore_schema_payload(), stderr=""))
    result = verify.verify_restored_schema("restore-db", "5432", "restore-user",
                                           "sovereign_restore_test", {})
    assert result["migration_heads"] == ["0023_banker_stmt_ingest"]
    assert result["critical_table_count"] == len(verify.REQUIRED_RESTORE_TABLES)
    assert set(result["force_rls_verified_tables"]) == verify.REQUIRED_FORCE_RLS_TABLES


def test_restore_schema_rejects_stale_migration_head(monkeypatch):
    from types import SimpleNamespace
    from app.scripts import database_restore_verify as verify

    monkeypatch.setattr(verify, "expected_migration_heads", lambda: ["0023_banker_stmt_ingest"])
    monkeypatch.setattr(verify.subprocess, "run", lambda *args, **kwargs:
                        SimpleNamespace(returncode=0, stdout=_restore_schema_payload().replace(
                            "0023_banker_stmt_ingest", "0022_banker_txn_ingest"), stderr=""))
    with pytest.raises(RuntimeError, match="Alembic revision"):
        verify.verify_restored_schema("restore-db", "5432", "restore-user",
                                       "sovereign_restore_test", {})


def test_restore_schema_rejects_missing_force_rls(monkeypatch):
    import json
    from types import SimpleNamespace
    from app.scripts import database_restore_verify as verify

    payload = json.loads(_restore_schema_payload())
    payload["rls"]["banker_ingested_statements"]["forced"] = False
    monkeypatch.setattr(verify, "expected_migration_heads", lambda: ["0023_banker_stmt_ingest"])
    monkeypatch.setattr(verify.subprocess, "run", lambda *args, **kwargs:
                        SimpleNamespace(returncode=0, stdout=json.dumps(payload), stderr=""))
    with pytest.raises(RuntimeError, match="FORCE RLS"):
        verify.verify_restored_schema("restore-db", "5432", "restore-user",
                                       "sovereign_restore_test", {})
