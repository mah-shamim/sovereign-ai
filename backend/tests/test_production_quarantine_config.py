import pytest

from app.core.config import validate_production_quarantine_storage


def valid_environment():
    return {
        "QUARANTINE_STORAGE_BACKEND": "s3",
        "QUARANTINE_S3_VERIFY_TLS": "true",
        "QUARANTINE_S3_ENDPOINT_URL": "https://objects.example.test",
        "QUARANTINE_S3_BUCKET": "primary-evidence",
        "QUARANTINE_S3_ACCESS_KEY": "access",
        "QUARANTINE_S3_SECRET_KEY": "secret",
        "QUARANTINE_S3_BACKUP_BUCKET": "backup-evidence",
        "QUARANTINE_S3_RESTORE_TEST_BUCKET": "restore-evidence",
    }


def test_production_quarantine_requires_isolated_tls_s3_targets():
    assert validate_production_quarantine_storage(valid_environment()) is True


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("QUARANTINE_STORAGE_BACKEND", "filesystem", "requires QUARANTINE_STORAGE_BACKEND=s3"),
        ("QUARANTINE_S3_VERIFY_TLS", "false", "requires QUARANTINE_S3_VERIFY_TLS=true"),
        ("QUARANTINE_S3_ENDPOINT_URL", "http://objects.example.test", "must use HTTPS"),
        ("QUARANTINE_S3_BUCKET", "", "requires QUARANTINE_S3_BUCKET"),
        ("QUARANTINE_S3_BACKUP_BUCKET", "", "requires distinct"),
        ("QUARANTINE_S3_RESTORE_TEST_BUCKET", "", "requires distinct"),
    ],
)
def test_production_quarantine_rejects_unsafe_or_incomplete_configuration(key, value, message):
    env = valid_environment()
    env[key] = value
    with pytest.raises(RuntimeError, match=message):
        validate_production_quarantine_storage(env)


def test_production_quarantine_rejects_bucket_aliasing():
    env = valid_environment()
    env["QUARANTINE_S3_RESTORE_TEST_BUCKET"] = env["QUARANTINE_S3_BUCKET"]
    with pytest.raises(RuntimeError, match="must all be different"):
        validate_production_quarantine_storage(env)


def test_production_quarantine_allows_aws_managed_endpoint_with_tls_verification():
    env = valid_environment()
    env["QUARANTINE_S3_ENDPOINT_URL"] = ""
    assert validate_production_quarantine_storage(env) is True


from app.core.config import validate_production_database_backup


def valid_database_backup_environment():
    return {
        "DATABASE_BACKUP_S3_BUCKET": "database-backups",
        "DATABASE_BACKUP_KMS_KEY_ID": "alias/sovereign-ai-backup",
        "DATABASE_BACKUP_KMS_REGION": "ap-southeast-1",
        "DATABASE_BACKUP_S3_VERIFY_TLS": "true",
        "DATABASE_BACKUP_S3_ENDPOINT_URL": "https://s3.example.test",
        "DATABASE_BACKUP_INTERVAL_SECONDS": "86400",
        "QUARANTINE_S3_BUCKET": "primary-evidence",
        "QUARANTINE_S3_BACKUP_BUCKET": "backup-evidence",
        "QUARANTINE_S3_RESTORE_TEST_BUCKET": "restore-evidence",
    }


def test_production_database_backup_requires_separate_encrypted_tls_destination():
    assert validate_production_database_backup(valid_database_backup_environment()) is True


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("DATABASE_BACKUP_S3_BUCKET", "", "requires DATABASE_BACKUP_S3_BUCKET"),
        ("DATABASE_BACKUP_KMS_KEY_ID", "", "requires DATABASE_BACKUP_KMS_KEY_ID"),
        ("DATABASE_BACKUP_KMS_REGION", "not-a-region", "valid DATABASE_BACKUP_KMS_REGION"),
        ("DATABASE_BACKUP_ENCRYPTION_KEY", "static-demo-key", "is demo-only"),
        ("DATABASE_BACKUP_KMS_ENDPOINT_URL", "https://kms.example.test", "overrides are forbidden"),
        ("DATABASE_BACKUP_S3_VERIFY_TLS", "false", "database backups require DATABASE_BACKUP_S3_VERIFY_TLS=true"),
        ("DATABASE_BACKUP_S3_ENDPOINT_URL", "http://s3.example.test", "must use HTTPS"),
        ("DATABASE_BACKUP_INTERVAL_SECONDS", "10", "at least 300"),
    ],
)
def test_production_database_backup_rejects_unsafe_configuration(key, value, message):
    env = valid_database_backup_environment()
    env[key] = value
    with pytest.raises(RuntimeError, match=message):
        validate_production_database_backup(env)


def test_production_database_backup_rejects_quarantine_bucket_reuse():
    env = valid_database_backup_environment()
    env["DATABASE_BACKUP_S3_BUCKET"] = env["QUARANTINE_S3_BACKUP_BUCKET"]
    with pytest.raises(RuntimeError, match="separate from all quarantine"):
        validate_production_database_backup(env)
