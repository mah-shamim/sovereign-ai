import base64
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt
import pyotp
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Depends, Header, HTTPException
from sqlalchemy import text

from .config import settings
from .db import db_session

def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return base64.b64encode(salt + digest).decode()

def verify_password(password: str, encoded: str) -> bool:
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) != 48:
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), raw[:16], 310_000)
        return hmac.compare_digest(raw[16:], digest)
    except Exception:
        return False

def issue_token(subject: str, role: str, tenant_id: str, session_id: str | None = None) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(subject), "role": role, "tenant": str(tenant_id),
        "sid": session_id or "test-session", "jti": str(uuid4()),
        "iat": now, "nbf": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "iss": settings.jwt_issuer,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")

def decode_token(token: str) -> dict:
    try:
        return jwt.decode(
            token, settings.jwt_secret, algorithms=["HS256"],
            issuer=settings.jwt_issuer, options={"require": ["sub", "exp", "iat", "iss", "sid", "tenant", "role"]},
            leeway=5,
        )
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")

def new_refresh_token(tenant_id: str) -> str:
    encoded_tenant = base64.urlsafe_b64encode(str(tenant_id).encode()).decode().rstrip("=")
    return encoded_tenant + "." + secrets.token_urlsafe(48)

def refresh_tenant(token: str) -> str:
    try:
        encoded, _secret = token.split(".", 1)
        tenant = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4)).decode()
        if not tenant or len(tenant) > 64:
            raise ValueError()
        return tenant
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def _mfa_keyring() -> tuple[dict[str, bytes], str]:
    """Load a versioned key ring. Keep old keys until every ciphertext is rotated."""
    import json

    keys: dict[str, bytes] = {}
    try:
        if settings.mfa_encryption_keys:
            parsed = json.loads(settings.mfa_encryption_keys)
            if not isinstance(parsed, dict) or not parsed:
                raise ValueError("key ring must be a non-empty JSON object")
            for key_id, encoded_key in parsed.items():
                if not isinstance(key_id, str) or not key_id or len(key_id) > 64:
                    raise ValueError("invalid key id")
                decoded = base64.b64decode(encoded_key, validate=True)
                if len(decoded) != 32:
                    raise ValueError("keys must decode to 32 bytes")
                keys[key_id] = decoded
        elif settings.mfa_encryption_key:
            decoded = base64.b64decode(settings.mfa_encryption_key, validate=True)
            if len(decoded) != 32:
                raise ValueError("legacy key must decode to 32 bytes")
            keys["legacy-v1"] = decoded
        active = settings.mfa_encryption_active_key_id or ("legacy-v1" if "legacy-v1" in keys else "")
        if not active or active not in keys:
            raise ValueError("active key id is missing from key ring")
        return keys, active
    except Exception as exc:
        raise HTTPException(status_code=503, detail="MFA encryption key ring is not configured correctly") from exc


def encrypt_mfa_secret(secret: str) -> str:
    keys, active = _mfa_keyring()
    nonce = secrets.token_bytes(12)
    aad = f"sovereign-ai:mfa:v2:{active}".encode()
    ciphertext = AESGCM(keys[active]).encrypt(nonce, secret.encode(), aad)
    return f"SMA2.{active}." + base64.b64encode(nonce + ciphertext).decode()


def decrypt_mfa_secret(encoded: str) -> str:
    try:
        if encoded.startswith("SMA2."):
            _prefix, key_id, payload = encoded.split(".", 2)
            keys, _active = _mfa_keyring()
            key = keys.get(key_id)
            if key is None:
                raise ValueError("key id is not present in configured key ring")
            raw = base64.b64decode(payload, validate=True)
            if len(raw) < 12 + 16:
                raise ValueError("encrypted MFA payload is truncated")
            return AESGCM(key).decrypt(
                raw[:12], raw[12:], f"sovereign-ai:mfa:v2:{key_id}".encode()
            ).decode()

        # Backward compatibility for existing v1 ciphertexts. Do not remove
        # this path until the rotation report confirms zero legacy rows.
        if not settings.mfa_encryption_key:
            raise ValueError("legacy MFA key is not configured")
        key = base64.b64decode(settings.mfa_encryption_key, validate=True)
        raw = base64.b64decode(encoded, validate=True)
        if len(key) != 32 or len(raw) < 12 + 16:
            raise ValueError("legacy MFA payload is invalid")
        return AESGCM(key).decrypt(raw[:12], raw[12:], b"sovereign-ai:mfa:v1").decode()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Unable to decrypt MFA secret; verify key ring and legacy key configuration") from exc

def verify_totp(encrypted_secret: str | None, otp: str | None) -> bool:
    if not encrypted_secret or not otp:
        return False
    return pyotp.TOTP(decrypt_mfa_secret(encrypted_secret)).verify(otp, valid_window=1)

async def current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")
    claims = decode_token(authorization[7:])
    tenant_id = str(claims["tenant"])
    with db_session(tenant_id) as db:
        row = db.execute(text("""
            SELECT s.id AS session_id, s.user_id, s.tenant_id, s.expires_at, s.revoked_at,
                   u.email, u.role, u.active
            FROM user_sessions s JOIN users u ON u.id=s.user_id
            WHERE s.id=:sid AND s.user_id=:uid AND s.tenant_id=:tenant
        """), {"sid": claims["sid"], "uid": claims["sub"], "tenant": tenant_id}).mappings().first()
        if not row or row["revoked_at"] is not None or row["expires_at"] <= datetime.now(timezone.utc) or not row["active"]:
            raise HTTPException(status_code=401, detail="Session is expired or revoked")
        if row["role"] != claims["role"]:
            raise HTTPException(status_code=401, detail="Session claims no longer match the account")
        permission_rows = db.execute(text("""
            SELECT DISTINCT p.permission_key
            FROM user_roles ur
            JOIN roles r ON r.id=ur.role_id
            JOIN role_permissions rp ON rp.role_id=r.id
            JOIN permissions p ON p.id=rp.permission_id
            WHERE ur.user_id=:uid AND ur.tenant_id=:tenant
              AND (r.tenant_id IS NULL OR r.tenant_id=:tenant)
        """), {"uid": claims["sub"], "tenant": tenant_id}).scalars().all()
        permissions = set(permission_rows)
    return {
        "sub": str(claims["sub"]), "role": row["role"], "tenant": tenant_id,
        "sid": str(claims["sid"]), "email": row["email"], "permissions": permissions,
    }

def require_roles(*roles):
    async def dependency(user=Depends(current_user)):
        # System Admin is not an implicit role-level bypass. Endpoints that accept
        # this role must include it explicitly in their allow-list.
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Insufficient role")
        return user
    return dependency

def require_permissions(*permissions):
    async def dependency(user=Depends(current_user)):
        # Navigation visibility is not an authorization grant. System Admin must
        # hold the same explicit endpoint permissions as every other account.
        # Tenant scoping remains enforced independently by current_user/db_session.
        granted = user["permissions"]
        if "*" not in granted and not set(permissions).issubset(granted):
            raise HTTPException(status_code=403, detail="Missing required permission")
        return user
    return dependency
