import hashlib, hmac, secrets, time, json, base64
from fastapi import HTTPException, Header
from .config import settings

def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return base64.b64encode(salt + digest).decode()

def verify_password(password: str, encoded: str) -> bool:
    try:
        raw = base64.b64decode(encoded)
        return hmac.compare_digest(raw[16:], hashlib.pbkdf2_hmac("sha256", password.encode(), raw[:16], 310_000))
    except Exception:
        return False

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def issue_token(subject: str, role: str, tenant_id: str) -> str:
    # Compact HMAC token for the starter. Replace with an OIDC provider / audited JWT library in production.
    header = _b64(b'{"alg":"HS256","typ":"JWT"}')
    payload = _b64(json.dumps({"sub":subject,"role":role,"tenant":tenant_id,"exp":int(time.time())+3600}).encode())
    signing = f"{header}.{payload}".encode()
    sig = _b64(hmac.new(settings.jwt_secret.encode(), signing, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"

def decode_token(token: str) -> dict:
    try:
        h,p,s = token.split(".")
        expected = _b64(hmac.new(settings.jwt_secret.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(s, expected): raise ValueError()
        payload = json.loads(base64.urlsafe_b64decode(p + "=" * (-len(p)%4)))
        if payload["exp"] < time.time(): raise ValueError()
        return payload
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired access token")

async def current_user(authorization: str | None = Header(default=None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer token required")
    return decode_token(authorization[7:])

def require_roles(*roles):
    async def dependency(user=__import__("fastapi").Depends(current_user)):
        if user["role"] not in roles and user["role"] != "platform_admin":
            raise HTTPException(status_code=403, detail="Insufficient role")
        return user
    return dependency
