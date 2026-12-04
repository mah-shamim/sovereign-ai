"""Private storage adapter for encrypted quarantine evidence.

The payload is already AES-GCM encrypted by quarantine.py before it reaches
this adapter. S3 objects are private and addressed by a tenant-scoped opaque key.
"""
import hashlib
import os
from pathlib import Path
from uuid import UUID


class ObjectStorageUnavailable(RuntimeError):
    """Object storage is not configured or cannot safely serve requests."""


def _safe_storage_key(storage_key: str) -> str:
    try:
        evidence_id = str(UUID(storage_key.removesuffix(".sqa")))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ObjectStorageUnavailable("Invalid quarantine storage key") from exc
    expected = evidence_id + ".sqa"
    if storage_key != expected:
        raise ObjectStorageUnavailable("Invalid quarantine storage key")
    return expected


def _tenant_prefix(tenant_id: str) -> str:
    if not tenant_id or len(tenant_id) > 256:
        raise ObjectStorageUnavailable("Invalid tenant identifier")
    return hashlib.sha256(tenant_id.encode("utf-8")).hexdigest()[:32]


class FilesystemQuarantineStore:
    def __init__(self, root: str):
        self.root = Path(root)

    def _path(self, tenant_id: str, storage_key: str) -> Path:
        _safe_storage_key(storage_key)
        # Legacy filesystem evidence uses UUID.sqa at the volume root.
        path = self.root / storage_key
        if path.parent.resolve() != self.root.resolve() or path.is_symlink():
            raise ObjectStorageUnavailable("Unsafe quarantine storage path")
        return path

    def ensure_ready(self) -> None:
        if not self.root.exists() or not self.root.is_dir():
            raise ObjectStorageUnavailable("Quarantine storage volume is not mounted")
        if self.root.is_symlink():
            raise ObjectStorageUnavailable("Quarantine storage root cannot be a symlink")

    def put(self, tenant_id: str, storage_key: str, payload: bytes) -> None:
        import os
        import tempfile
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        target = self._path(tenant_id, storage_key)
        fd, temporary = tempfile.mkstemp(prefix=".pending-", dir=self.root)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
            os.chmod(target, 0o600)
        except Exception:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def get(self, tenant_id: str, storage_key: str) -> bytes:
        self.ensure_ready()
        return self._path(tenant_id, storage_key).read_bytes()

    def exists(self, tenant_id: str, storage_key: str) -> bool:
        self.ensure_ready()
        path = self._path(tenant_id, storage_key)
        return path.exists()

    def delete(self, tenant_id: str, storage_key: str) -> bool:
        self.ensure_ready()
        path = self._path(tenant_id, storage_key)
        existed = path.exists()
        if existed:
            if not path.is_file():
                raise ObjectStorageUnavailable("Quarantine evidence is not a regular file")
            path.unlink()
        return existed


class S3QuarantineStore:
    def __init__(self, endpoint_url: str, bucket: str, region: str,
                 access_key: str, secret_key: str, verify_tls: bool = True,
                 client=None):
        if not bucket or not region or not access_key or not secret_key:
            raise ObjectStorageUnavailable("S3 quarantine storage credentials and bucket are required")
        if endpoint_url and not endpoint_url.startswith("https://") and verify_tls:
            raise ObjectStorageUnavailable("S3 endpoint must use HTTPS when TLS verification is enabled")
        self.bucket = bucket
        self.client = client
        self._client_options = {
            "endpoint_url": endpoint_url or None,
            "region_name": region,
            "aws_access_key_id": access_key,
            "aws_secret_access_key": secret_key,
            "verify": verify_tls,
        }

    def _get_client(self):
        if self.client is None:
            try:
                import boto3
                from botocore.config import Config
                self.client = boto3.client(
                    "s3", **self._client_options,
                    config=Config(s3={"addressing_style": "path"}, retries={"max_attempts": 4, "mode": "standard"}),
                )
            except Exception as exc:
                raise ObjectStorageUnavailable("Unable to initialize S3-compatible storage client") from exc
        return self.client

    def _key(self, tenant_id: str, storage_key: str) -> str:
        return f"quarantine/{_tenant_prefix(tenant_id)}/{_safe_storage_key(storage_key)}"

    def ensure_ready(self) -> None:
        try:
            self._get_client().head_bucket(Bucket=self.bucket)
        except Exception as exc:
            raise ObjectStorageUnavailable("S3 quarantine bucket is unavailable") from exc

    def put(self, tenant_id: str, storage_key: str, payload: bytes) -> None:
        try:
            self._get_client().put_object(
                Bucket=self.bucket, Key=self._key(tenant_id, storage_key),
                Body=payload, ContentType="application/octet-stream",
                Metadata={"encryption": "application-aes-256-gcm"},
            )
        except Exception as exc:
            raise ObjectStorageUnavailable("Unable to store encrypted quarantine evidence") from exc

    def get(self, tenant_id: str, storage_key: str) -> bytes:
        try:
            response = self._get_client().get_object(
                Bucket=self.bucket, Key=self._key(tenant_id, storage_key)
            )
            return response["Body"].read()
        except Exception as exc:
            raise ObjectStorageUnavailable("Unable to read quarantine evidence") from exc

    def exists(self, tenant_id: str, storage_key: str) -> bool:
        try:
            self._get_client().head_object(
                Bucket=self.bucket, Key=self._key(tenant_id, storage_key)
            )
            return True
        except Exception as exc:
            code = getattr(exc, "response", {}).get("Error", {}).get("Code")
            if code in {"404", "NoSuchKey", "NotFound"}:
                return False
            raise ObjectStorageUnavailable("Unable to verify quarantine evidence object") from exc

    def delete(self, tenant_id: str, storage_key: str) -> bool:
        existed = self.exists(tenant_id, storage_key)
        if existed:
            try:
                self._get_client().delete_object(
                    Bucket=self.bucket, Key=self._key(tenant_id, storage_key)
                )
            except Exception as exc:
                raise ObjectStorageUnavailable("Unable to delete expired quarantine evidence") from exc
        return existed


def get_quarantine_store(storage_dir: str | None = None):
    backend = os.getenv("QUARANTINE_STORAGE_BACKEND", "filesystem").strip().lower()
    if backend == "filesystem":
        return FilesystemQuarantineStore(storage_dir or os.getenv(
            "QUARANTINE_STORAGE_DIR", "/var/lib/sovereign/quarantine"
        ))
    if backend == "s3":
        verify_tls = os.getenv("QUARANTINE_S3_VERIFY_TLS", "true").lower() in {"1", "true", "yes"}
        if os.getenv("ENVIRONMENT", "development") == "production" and not verify_tls:
            raise ObjectStorageUnavailable("Production S3 storage requires TLS certificate verification")
        return S3QuarantineStore(
            endpoint_url=os.getenv("QUARANTINE_S3_ENDPOINT_URL", ""),
            bucket=os.getenv("QUARANTINE_S3_BUCKET", ""),
            region=os.getenv("QUARANTINE_S3_REGION", "us-east-1"),
            access_key=os.getenv("QUARANTINE_S3_ACCESS_KEY", ""),
            secret_key=os.getenv("QUARANTINE_S3_SECRET_KEY", ""),
            verify_tls=verify_tls,
        )
    raise ObjectStorageUnavailable("QUARANTINE_STORAGE_BACKEND must be filesystem or s3")
