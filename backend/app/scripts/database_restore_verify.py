"""Verify an encrypted PostgreSQL backup by restoring it into an isolated test database.

The archive is authenticated before pg_restore receives any plaintext. Plaintext is
streamed through a pipe and is never written to a file. The target database must
have a name ending in _restore_test and is never dropped or cleaned by this tool.
"""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from alembic.config import Config
from alembic.script import ScriptDirectory
from urllib.parse import unquote, urlsplit

import boto3

from app.scripts.database_backup import _DiscardWriter, _envelope_decryption_key, decrypt_stream


def pg_restore_target(database_url: str) -> tuple[list[str], dict[str, str], str, str]:
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgresql", "postgresql+psycopg", "postgres"}:
        raise RuntimeError("Restore target must be a PostgreSQL URL")
    database = unquote(parsed.path.lstrip("/"))
    if not parsed.hostname or not database:
        raise RuntimeError("Restore target URL must include a host and database")
    if not database.endswith("_restore_test"):
        raise RuntimeError("Restore target database name must end in _restore_test")
    source_url = os.getenv("MIGRATION_DATABASE_URL") or os.getenv("DATABASE_URL", "")
    if not source_url:
        raise RuntimeError("Source DATABASE_URL must be configured to enforce restore isolation")
    source = urlsplit(source_url)
    source_database = unquote(source.path.lstrip("/"))
    if not source.hostname or not source_database:
        raise RuntimeError("Configured source DATABASE_URL is invalid")
    if parsed.hostname.lower() == source.hostname.lower():
        raise RuntimeError("Restore target must use a separate PostgreSQL host from the source")
    if database == source_database:
        raise RuntimeError("Restore target database must differ from the source database")
    command = [
        "pg_restore", "--no-password", "--exit-on-error", "--no-owner",
        "--no-privileges", "--host", parsed.hostname,
        "--port", str(parsed.port or 5432),
        "--username", unquote(parsed.username or ""),
        "--dbname", database,
    ]
    env = os.environ.copy()
    if parsed.password:
        env["PGPASSWORD"] = unquote(parsed.password)
    query = dict(item.split("=", 1) for item in parsed.query.split("&") if "=" in item)
    if query.get("sslmode"):
        env["PGSSLMODE"] = query["sslmode"]
    return command, env, parsed.hostname, database



REQUIRED_RESTORE_TABLES = {
    "tenants", "users", "audit_events", "banking_accounts", "banking_transactions",
    "model_releases", "active_model_releases", "model_governance_audit",
    "banker_api_nonces", "banker_ingested_transactions", "banker_ingested_statements",
}
REQUIRED_FORCE_RLS_TABLES = {
    "model_releases", "active_model_releases", "model_governance_audit",
    "banker_api_nonces", "banker_ingested_transactions", "banker_ingested_statements",
}


def expected_migration_heads() -> list[str]:
    """Resolve the current source-code migration heads, not a hard-coded revision."""
    config_path = Path(__file__).resolve().parents[2] / "alembic.ini"
    if not config_path.is_file():
        raise RuntimeError("Alembic configuration is unavailable for restore verification")
    config = Config(str(config_path))
    config.set_main_option("script_location", str(config_path.parent / "migrations"))
    heads = sorted(ScriptDirectory.from_config(config).get_heads())
    if not heads:
        raise RuntimeError("No Alembic migration head is configured")
    return heads


def verify_restored_schema(host: str, port: str, username: str, database: str,
                           env: dict[str, str]) -> dict:
    """Verify critical tables, current migration head and FORCE RLS after restore."""
    query = """
    SELECT json_build_object(
      'migration_versions', COALESCE((SELECT json_agg(version_num ORDER BY version_num)
                                       FROM alembic_version), '[]'::json),
      'tables', COALESCE((SELECT json_agg(table_name ORDER BY table_name)
                          FROM information_schema.tables
                          WHERE table_schema='public' AND table_name = ANY(ARRAY[
                            'tenants','users','audit_events','banking_accounts','banking_transactions',
                            'model_releases','active_model_releases','model_governance_audit',
                            'banker_api_nonces','banker_ingested_transactions','banker_ingested_statements'
                          ])), '[]'::json),
      'rls', COALESCE((SELECT json_object_agg(c.relname,
                         json_build_object('enabled',c.relrowsecurity,'forced',c.relforcerowsecurity))
                       FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
                       WHERE n.nspname='public' AND c.relname::text = ANY(ARRAY[
                         'model_releases','active_model_releases','model_governance_audit',
                         'banker_api_nonces','banker_ingested_transactions','banker_ingested_statements'
                       ])), '{}'::json)
    )::text
    """
    verify = ["psql", "--no-password", "--host", host, "--port", port,
              "--username", username, "--dbname", database, "-Atqc", query]
    result = subprocess.run(verify, env=env, capture_output=True, text=True, check=False)
    if result.returncode:
        raise RuntimeError(f"Restored database schema verification failed with exit code {result.returncode}")
    try:
        evidence = json.loads(result.stdout.strip())
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Restore schema verification returned invalid JSON") from exc

    actual_heads = evidence.get("migration_versions") or []
    expected_heads = expected_migration_heads()
    if sorted(actual_heads) != expected_heads:
        raise RuntimeError("Restored database Alembic revision does not match current source migration head")
    actual_tables = set(evidence.get("tables") or [])
    missing = REQUIRED_RESTORE_TABLES - actual_tables
    if missing:
        raise RuntimeError("Restored database is missing required tables: " + ", ".join(sorted(missing)))
    rls = evidence.get("rls") or {}
    unsafe = sorted(name for name in REQUIRED_FORCE_RLS_TABLES
                    if not rls.get(name, {}).get("enabled") or not rls.get(name, {}).get("forced"))
    if unsafe:
        raise RuntimeError("Restored database is missing enabled FORCE RLS: " + ", ".join(unsafe))
    return {
        "critical_table_count": len(actual_tables),
        "migration_heads": actual_heads,
        "force_rls_verified_tables": sorted(REQUIRED_FORCE_RLS_TABLES),
    }

def restore_authenticated_archive(archive, target_url: str) -> dict:
    key = _envelope_decryption_key(archive)
    # Authenticate the complete GCM tag before pg_restore can mutate the target.
    archive.seek(0)
    expected_digest, expected_bytes = decrypt_stream(archive, _DiscardWriter(), key)
    archive.seek(0)

    command, env, host, database = pg_restore_target(target_url)
    with tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=errors, env=env)
        try:
            digest, restored_bytes = decrypt_stream(archive, process.stdin, key)
        finally:
            process.stdin.close()
        code = process.wait()
        if code:
            errors.seek(0)
            detail = errors.read(4096).decode("utf-8", "replace")
            raise RuntimeError(f"pg_restore failed with exit code {code}: {detail}")
    if digest != expected_digest or restored_bytes != expected_bytes:
        raise RuntimeError("Backup changed between authentication and restore")

    schema_evidence = verify_restored_schema(
        host, command[command.index("--port") + 1],
        command[command.index("--username") + 1], database, env,
    )
    return {
        "operation": "postgresql-isolated-restore-verification",
        "status": "verified",
        "target_host": host,
        "target_database": database,
        "plaintext_bytes": restored_bytes,
        "plaintext_sha256": digest,
        **schema_evidence,
        "plaintext_persisted_to_disk": False,
        "target_database_dropped_or_cleaned": False,
    }


def run_restore_verification(bucket: str, object_key: str, target_url: str) -> dict:
    if not bucket.strip() or not object_key.strip():
        raise RuntimeError("Backup bucket and object key are required")
    client = boto3.client(
        "s3",
        endpoint_url=os.getenv("DATABASE_BACKUP_S3_ENDPOINT_URL") or None,
        region_name=os.getenv("DATABASE_BACKUP_S3_REGION") or None,
        verify=os.getenv("DATABASE_BACKUP_S3_VERIFY_TLS", "true").lower() in {"1", "true", "yes"},
    )
    with tempfile.TemporaryFile() as archive:
        client.download_fileobj(bucket, object_key, archive)
        archive.seek(0)
        result = restore_authenticated_archive(archive, target_url)
    result.update({"bucket": bucket, "object_key": object_key})
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bucket", default=os.getenv("DATABASE_BACKUP_S3_BUCKET", ""))
    parser.add_argument("--object-key", required=True)
    args = parser.parse_args()
    target = os.getenv("DATABASE_RESTORE_TARGET_URL", "")
    if not target:
        raise RuntimeError("DATABASE_RESTORE_TARGET_URL is required")
    print(run_restore_verification(args.bucket, args.object_key, target))


if __name__ == "__main__":
    main()
