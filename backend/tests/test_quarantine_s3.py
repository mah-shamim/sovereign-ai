import base64

from app.core.object_storage import S3QuarantineStore
from app.core.quarantine import store_evidence, _read_evidence


class MemoryBody:
    def __init__(self, payload):
        self.payload = payload

    def read(self):
        return self.payload


class MemoryS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, **kwargs):
        self.objects[(Bucket, Key)] = Body

    def get_object(self, Bucket, Key):
        return {"Body": MemoryBody(self.objects[(Bucket, Key)])}


def test_quarantine_encrypts_before_s3_upload_and_binds_tenant(monkeypatch):
    client = MemoryS3()
    store = S3QuarantineStore(
        "https://objects.example.test", "private-evidence", "us-east-1",
        "access", "secret", client=client,
    )
    monkeypatch.setattr("app.core.quarantine.get_quarantine_store", lambda storage_dir=None: store)
    key = base64.b64encode(b"z" * 32).decode()
    raw = b"confidential financial evidence"

    evidence_id, digest = store_evidence(raw, "tenant-a", "/unused", key)
    object_key = store._key("tenant-a", evidence_id + ".sqa")
    encrypted_payload = client.objects[("private-evidence", object_key)]

    assert raw not in encrypted_payload
    assert digest == __import__("hashlib").sha256(raw).hexdigest()
    assert _read_evidence(evidence_id, "tenant-a", "/unused", key) == raw
    import pytest
    from app.core.quarantine import QuarantineUnavailable
    with pytest.raises(QuarantineUnavailable):
        _read_evidence(evidence_id, "tenant-b", "/unused", key)
