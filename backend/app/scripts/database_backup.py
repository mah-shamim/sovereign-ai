"""Client-side encrypted PostgreSQL logical backups to a separate S3 bucket.

The plaintext pg_dump stream is never written to disk. Only authenticated AES-256-GCM
ciphertext is spooled locally before upload. Bucket lifecycle, Object Lock, IAM and
KMS custody remain infrastructure responsibilities.
"""
import argparse
import base64
import hashlib
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urlsplit
from uuid import uuid4

import boto3
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes


MAGIC = b"SQDB1"
KMS_MAGIC = b"SQDB2"
CHUNK_SIZE = 1024 * 1024


def _key(encoded: str) -> bytes:
    try:
        key = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise RuntimeError("DATABASE_BACKUP_ENCRYPTION_KEY must be base64-encoded 32 bytes") from exc
    if len(key) != 32:
        raise RuntimeError("DATABASE_BACKUP_ENCRYPTION_KEY must be base64-encoded 32 bytes")
    return key


def encrypt_stream(source, destination, key: bytes, wrapped_data_key: bytes | None = None) -> tuple[str, int]:
    nonce = os.urandom(12)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    if wrapped_data_key is None:
        destination.write(MAGIC + nonce)
    else:
        if len(wrapped_data_key) > 65535:
            raise ValueError("KMS wrapped data key is too large")
        destination.write(KMS_MAGIC + len(wrapped_data_key).to_bytes(2, "big") + wrapped_data_key + nonce)
    digest = hashlib.sha256()
    total = 0
    while True:
        chunk = source.read(CHUNK_SIZE)
        if not chunk:
            break
        ciphertext = encryptor.update(chunk)
        destination.write(ciphertext)
        digest.update(chunk)
        total += len(chunk)
    destination.write(encryptor.finalize())
    destination.write(encryptor.tag)
    destination.flush()
    return digest.hexdigest(), total


class _DiscardWriter:
    """Consume verified plaintext chunks without persisting plaintext to disk."""
    def write(self, payload: bytes) -> int:
        return len(payload)

    def flush(self) -> None:
        return None


def decrypt_stream(source, destination, key: bytes) -> tuple[str, int]:
    prefix = source.read(len(KMS_MAGIC))
    wrapped_data_key = None
    if prefix == KMS_MAGIC:
        size_bytes = source.read(2)
        if len(size_bytes) != 2:
            raise ValueError("Invalid KMS envelope header")
        wrapped_size = int.from_bytes(size_bytes, "big")
        if wrapped_size < 1 or wrapped_size > 65535:
            raise ValueError("Invalid KMS wrapped data key length")
        wrapped_data_key = source.read(wrapped_size)
        nonce = source.read(12)
        header_length = len(KMS_MAGIC) + 2 + wrapped_size + 12
        if len(wrapped_data_key) != wrapped_size or len(nonce) != 12:
            raise ValueError("Truncated KMS envelope header")
    elif prefix.startswith(MAGIC):
        nonce = prefix[len(MAGIC):] + source.read(12 - (len(prefix) - len(MAGIC)))
        header_length = len(MAGIC) + 12
    else:
        raise ValueError("Invalid database backup envelope")
    if wrapped_data_key is not None:
        key = _unwrap_backup_data_key(wrapped_data_key)
    source.seek(0, os.SEEK_END)
    end = source.tell()
    payload_start = header_length
    if end < payload_start + 16:
        raise ValueError("Truncated database backup")
    ciphertext_length = end - payload_start - 16
    source.seek(end - 16)
    tag = source.read(16)
    source.seek(payload_start)
    decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
    digest = hashlib.sha256()
    remaining = ciphertext_length
    total = 0
    while remaining:
        chunk = source.read(min(CHUNK_SIZE, remaining))
        if not chunk:
            raise ValueError("Truncated database backup ciphertext")
        remaining -= len(chunk)
        plaintext = decryptor.update(chunk)
        destination.write(plaintext)
        digest.update(plaintext)
        total += len(plaintext)
    destination.write(decryptor.finalize())
    destination.flush()
    return digest.hexdigest(), total


def _pg_dump_environment(database_url: str) -> tuple[list[str], dict[str, str]]:
    parsed = urlsplit(database_url)
    if parsed.scheme not in {"postgresql", "postgresql+psycopg", "postgres"}:
        raise RuntimeError("Database backup requires a PostgreSQL DATABASE_URL")
    if not parsed.hostname or not parsed.path.strip("/"):
        raise RuntimeError("DATABASE_URL must include a PostgreSQL host and database name")
    command = [
        "pg_dump", "--no-password", "--format=custom",
        "--host", parsed.hostname,
        "--port", str(parsed.port or 5432),
        "--username", unquote(parsed.username or ""),
        "--dbname", unquote(parsed.path.lstrip("/")),
    ]
    env = os.environ.copy()
    if parsed.password:
        env["PGPASSWORD"] = unquote(parsed.password)
    query = dict(item.split("=", 1) for item in parsed.query.split("&") if "=" in item)
    if query.get("sslmode"):
        env["PGSSLMODE"] = query["sslmode"]
    return command, env


def _backup_data_key() -> tuple[bytes, bytes | None, str]:
    kms_key_id = os.getenv("DATABASE_BACKUP_KMS_KEY_ID", "").strip()
    if kms_key_id:
        context = {"purpose": "sovereign-ai-postgresql-backup", "format": "SQDB2"}
        kms = boto3.client(
            "kms",
            region_name=os.getenv("DATABASE_BACKUP_KMS_REGION") or os.getenv("AWS_REGION"),
            endpoint_url=os.getenv("DATABASE_BACKUP_KMS_ENDPOINT_URL") or None,
        )
        result = kms.generate_data_key(KeyId=kms_key_id, KeySpec="AES_256", EncryptionContext=context)
        plaintext, ciphertext = result.get("Plaintext"), result.get("CiphertextBlob")
        if not plaintext or len(plaintext) != 32 or not ciphertext:
            raise RuntimeError("AWS KMS GenerateDataKey returned an invalid data key")
        return plaintext, ciphertext, "AWS-KMS-envelope-AES-256-GCM"
    if os.getenv("ENVIRONMENT", "development").lower() == "production":
        raise RuntimeError("Production backup requires DATABASE_BACKUP_KMS_KEY_ID; static key fallback is disabled")
    return _key(os.getenv("DATABASE_BACKUP_ENCRYPTION_KEY", "")), None, "local-demo-AES-256-GCM"


def _unwrap_backup_data_key(wrapped: bytes) -> bytes:
    kms = boto3.client(
        "kms",
        region_name=os.getenv("DATABASE_BACKUP_KMS_REGION") or os.getenv("AWS_REGION"),
        endpoint_url=os.getenv("DATABASE_BACKUP_KMS_ENDPOINT_URL") or None,
    )
    result = kms.decrypt(
        CiphertextBlob=wrapped,
        EncryptionContext={"purpose": "sovereign-ai-postgresql-backup", "format": "SQDB2"},
    )
    plaintext = result.get("Plaintext")
    if not plaintext or len(plaintext) != 32:
        raise RuntimeError("AWS KMS Decrypt returned an invalid data key")
    return plaintext


def _envelope_decryption_key(archive) -> bytes:
    archive.seek(0)
    magic = archive.read(len(KMS_MAGIC))
    archive.seek(0)
    if magic == KMS_MAGIC:
        # decrypt_stream unwraps the per-backup key with AWS KMS.
        return b"\x00" * 32
    return _key(os.getenv("DATABASE_BACKUP_ENCRYPTION_KEY", ""))


def run_backup(dry_run: bool = False) -> dict:
    database_url = os.getenv("MIGRATION_DATABASE_URL") or os.getenv("DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("MIGRATION_DATABASE_URL or DATABASE_URL is required")
    bucket = os.getenv("DATABASE_BACKUP_S3_BUCKET", "").strip()
    if not bucket:
        raise RuntimeError("DATABASE_BACKUP_S3_BUCKET is required")
    key, wrapped_data_key, encryption_mode = _backup_data_key()
    prefix = os.getenv("DATABASE_BACKUP_S3_PREFIX", "postgresql").strip("/")
    command, env = _pg_dump_environment(database_url)

    with tempfile.TemporaryFile() as encrypted, tempfile.TemporaryFile() as errors:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=errors, env=env)
        try:
            plaintext_sha256, plaintext_bytes = encrypt_stream(process.stdout, encrypted, key, wrapped_data_key)
        finally:
            process.stdout.close()
        return_code = process.wait()
        if return_code:
            errors.seek(0)
            detail = errors.read(4096).decode("utf-8", "replace")
            raise RuntimeError(f"pg_dump failed with exit code {return_code}: {detail}")
        encrypted.seek(0)
        # Authenticate the complete archive before any remote upload.
        digest, restored_bytes = decrypt_stream(encrypted, _DiscardWriter(), key)
        if digest != plaintext_sha256 or restored_bytes != plaintext_bytes:
            raise RuntimeError("Local encrypted-backup authentication/checksum verification failed")
        encrypted.seek(0, os.SEEK_END)
        encrypted_bytes = encrypted.tell()
        encrypted.seek(0)
        object_name = datetime.now(timezone.utc).strftime("%Y/%m/%d/%H%M%S") + "-" + uuid4().hex + ".sqdb"
        object_key = f"{prefix}/{object_name}" if prefix else object_name
        if not dry_run:
            client = boto3.client(
                "s3",
                endpoint_url=os.getenv("DATABASE_BACKUP_S3_ENDPOINT_URL") or None,
                region_name=os.getenv("DATABASE_BACKUP_S3_REGION") or None,
                verify=os.getenv("DATABASE_BACKUP_S3_VERIFY_TLS", "true").lower() in {"1", "true", "yes"},
            )
            client.upload_fileobj(
                encrypted, bucket, object_key,
                ExtraArgs={"ServerSideEncryption": "AES256", "ContentType": "application/octet-stream", "Metadata": {"envelope-format": "SQDB2" if wrapped_data_key is not None else "SQDB1", **({"kms-key-id": os.getenv("DATABASE_BACKUP_KMS_KEY_ID")} if wrapped_data_key is not None else {})}},
            )
    return {
        "operation": "postgresql-logical-backup",
        "mode": "dry-run" if dry_run else "uploaded",
        "bucket": bucket,
        "object_key": None if dry_run else object_key,
        "plaintext_bytes": plaintext_bytes,
        "encrypted_bytes": encrypted_bytes,
        "plaintext_sha256": plaintext_sha256,
        "client_side_encryption": encryption_mode,
        "kms_key_id": os.getenv("DATABASE_BACKUP_KMS_KEY_ID") or None,
        "authenticated_local_round_trip": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Create and authenticate an encrypted backup without uploading")
    args = parser.parse_args()
    print(run_backup(dry_run=args.dry_run))


if __name__ == "__main__":
    main()
