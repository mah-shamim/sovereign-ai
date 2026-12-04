import pytest

from app.core.object_storage import (
    ObjectStorageUnavailable,
    S3QuarantineStore,
    _tenant_prefix,
    get_quarantine_store,
)


class FakeS3:
    def __init__(self):
        self.objects = {}
        self.bucket_checks = 0

    def head_bucket(self, Bucket):
        self.bucket_checks += 1
        assert Bucket == "private-evidence"

    def put_object(self, Bucket, Key, Body, **kwargs):
        self.objects[(Bucket, Key)] = Body

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise FakeClientError("404")
        return {"Body": FakeBody(self.objects[(Bucket, Key)])}

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise FakeClientError("404")

    def delete_object(self, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


class FakeBody:
    def __init__(self, value):
        self.value = value

    def read(self):
        return self.value


class FakeClientError(Exception):
    def __init__(self, code):
        self.response = {"Error": {"Code": code}}


def make_store(client=None):
    return S3QuarantineStore(
        endpoint_url="https://objects.example.test",
        bucket="private-evidence",
        region="us-east-1",
        access_key="access",
        secret_key="secret",
        verify_tls=True,
        client=client or FakeS3(),
    )


def test_s3_store_uses_tenant_scoped_opaque_object_keys_and_roundtrips():
    client = FakeS3()
    store = make_store(client)
    storage_key = "8b2fbe7e-3b2e-4e62-a7a2-4d4e6a2a12af.sqa"
    payload = b"SQA1:already-encrypted-payload"

    store.ensure_ready()
    store.put("institution-alpha", storage_key, payload)

    key_a = store._key("institution-alpha", storage_key)
    key_b = store._key("institution-beta", storage_key)
    assert key_a.startswith("quarantine/")
    assert "institution-alpha" not in key_a
    assert key_a != key_b
    assert store.exists("institution-alpha", storage_key)
    assert store.get("institution-alpha", storage_key) == payload
    assert store.delete("institution-alpha", storage_key) is True
    assert not store.exists("institution-alpha", storage_key)


def test_s3_store_rejects_invalid_storage_keys():
    store = make_store()
    with pytest.raises(ObjectStorageUnavailable):
        store._key("tenant-a", "../outside.sqa")
    with pytest.raises(ObjectStorageUnavailable):
        store._key("tenant-a", "not-a-uuid.sqa")


def test_s3_store_requires_credentials_and_tls_for_secure_endpoint():
    with pytest.raises(ObjectStorageUnavailable):
        S3QuarantineStore("", "private-evidence", "us-east-1", "", "secret")
    with pytest.raises(ObjectStorageUnavailable):
        S3QuarantineStore("http://objects.example.test", "private-evidence",
                          "us-east-1", "access", "secret", verify_tls=True)


def test_production_rejects_disabled_s3_tls(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("QUARANTINE_STORAGE_BACKEND", "s3")
    monkeypatch.setenv("QUARANTINE_S3_VERIFY_TLS", "false")
    monkeypatch.setenv("QUARANTINE_S3_BUCKET", "private-evidence")
    monkeypatch.setenv("QUARANTINE_S3_REGION", "us-east-1")
    monkeypatch.setenv("QUARANTINE_S3_ACCESS_KEY", "access")
    monkeypatch.setenv("QUARANTINE_S3_SECRET_KEY", "secret")
    with pytest.raises(ObjectStorageUnavailable):
        get_quarantine_store("/tmp/quarantine")


def test_tenant_prefix_is_one_way_and_stable():
    assert _tenant_prefix("tenant-a") == _tenant_prefix("tenant-a")
    assert _tenant_prefix("tenant-a") != _tenant_prefix("tenant-b")
    assert "tenant-a" not in _tenant_prefix("tenant-a")
