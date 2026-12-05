"""Authenticated encryption for durable email payloads.

Recipient addresses and bearer reset URLs are encrypted together; the outbox table
stores ciphertext only. Use a dedicated key, never the quarantine/MFA key.
"""
import base64
import json
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import settings


def _key() -> bytes:
    try:
        key = base64.b64decode(settings.email_outbox_encryption_key, validate=True)
    except Exception as exc:
        raise RuntimeError("EMAIL_OUTBOX_ENCRYPTION_KEY must be base64-encoded 32-byte key") from exc
    if len(key) != 32:
        raise RuntimeError("EMAIL_OUTBOX_ENCRYPTION_KEY must be base64-encoded 32-byte key")
    return key


def is_configured() -> bool:
    try:
        return len(_key()) == 32
    except RuntimeError:
        return False


def encrypt_email_payload(message_id: str, tenant_id: str, payload: dict) -> bytes:
    nonce = os.urandom(12)
    aad = f"sovereign-ai:email-outbox:v1:{tenant_id}:{message_id}".encode()
    plaintext = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
    return nonce + AESGCM(_key()).encrypt(nonce, plaintext, aad)


def decrypt_email_payload(message_id: str, tenant_id: str, ciphertext: bytes) -> dict:
    if len(ciphertext) < 13:
        raise ValueError("Invalid email outbox ciphertext")
    nonce, encrypted = ciphertext[:12], ciphertext[12:]
    aad = f"sovereign-ai:email-outbox:v1:{tenant_id}:{message_id}".encode()
    plaintext = AESGCM(_key()).decrypt(nonce, encrypted, aad)
    payload = json.loads(plaintext)
    if not isinstance(payload, dict) or set(payload) != {"recipient", "reset_url"}:
        raise ValueError("Invalid email outbox payload")
    if not isinstance(payload["recipient"], str) or not isinstance(payload["reset_url"], str):
        raise ValueError("Invalid email outbox payload")
    return payload
