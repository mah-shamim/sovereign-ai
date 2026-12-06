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
