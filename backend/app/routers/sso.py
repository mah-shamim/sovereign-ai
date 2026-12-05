"""Tenant-scoped OIDC SSO with PKCE, one-time state and mandatory local MFA."""
import base64, hashlib, ipaddress, secrets, socket
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlparse
from uuid import uuid4
import httpx, jwt, pyotp, hmac
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, HttpUrl, model_validator
from sqlalchemy import text
from app.core.audit import audit_event
from app.core.config import settings
from app.core.db import db_session
from app.core.security import current_user, decrypt_mfa_secret, issue_token, new_refresh_token, token_hash

router = APIRouter(prefix="/auth/sso/oidc", tags=["enterprise-sso"])
TIMEOUT = httpx.Timeout(8.0, connect=3.0)
ALGORITHMS = {"RS256", "ES256"}
TTL = timedelta(minutes=5)

class ProviderIn(BaseModel):
    issuer: HttpUrl
    client_id: str = Field(min_length=1, max_length=300)
    client_secret: str = Field(min_length=1, max_length=2000)
    enabled: bool = True

class MfaIn(BaseModel):
    challenge: str = Field(min_length=20, max_length=4096)
    otp: str | None = Field(default=None, pattern=r"^\d{6}$")
    recovery_code: str | None = Field(default=None, min_length=12, max_length=40)

    @model_validator(mode="after")
    def require_exactly_one_method(self):
        if bool(self.otp) == bool(self.recovery_code):
            raise ValueError("Provide exactly one MFA method")
        return self

def _key():
    try:
        key = base64.b64decode(settings.oidc_encryption_key, validate=True)
        if len(key) != 32: raise ValueError()
        return key
    except Exception as exc:
        raise HTTPException(503, "OIDC encryption key is not configured") from exc

def _crypt(value, tenant, purpose, decrypt=False):
    aad = f"sovereign-ai:oidc:v1:{tenant}:{purpose}".encode()
    try:
        aes = AESGCM(_key())
        if decrypt:
            raw = base64.b64decode(value, validate=True)
            return aes.decrypt(raw[:12], raw[12:], aad).decode()
        nonce = secrets.token_bytes(12)
        return base64.b64encode(nonce + aes.encrypt(nonce, value.encode(), aad)).decode()
    except HTTPException: raise
    except Exception as exc: raise HTTPException(503, "OIDC secret/transaction encryption failure") from exc

def _safe_url(value):
    p = urlparse(value)
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.port not in (None, 443):
        raise HTTPException(400, "OIDC endpoints must use HTTPS on port 443")
    host = p.hostname.rstrip(".").lower()
    allowed_hosts = getattr(settings, "oidc_allowed_hosts", ())
    if settings.environment == "production" and host not in allowed_hosts:
        raise HTTPException(400, "OIDC host is not in the configured production allowlist")
    if host in {"localhost", "metadata.google.internal"} or host.endswith((".localhost", ".local", ".internal")):
        raise HTTPException(400, "Private OIDC hosts are forbidden")
    try:
        ips = {x[4][0] for x in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)}
        if not ips or any(not ipaddress.ip_address(x).is_global for x in ips): raise ValueError()
    except Exception as exc: raise HTTPException(400, "OIDC host must resolve only to public IPs") from exc

def _get_json(url):
    _safe_url(url)
    try:
        with httpx.Client(timeout=TIMEOUT, follow_redirects=False) as c:
            r = c.get(url, headers={"Accept":"application/json"}); r.raise_for_status()
            data = r.json()
            if not isinstance(data, dict): raise ValueError()
            return data
    except HTTPException: raise
    except Exception as exc: raise HTTPException(503, "OIDC provider unavailable") from exc

def _discovery(issuer):
    issuer = issuer.rstrip("/")
    _safe_url(issuer)
    m = _get_json(issuer + "/.well-known/openid-configuration")
    if m.get("issuer", "").rstrip("/") != issuer or "code" not in m.get("response_types_supported", []):
        raise HTTPException(400, "OIDC issuer or authorization-code metadata mismatch")
    for k in ("authorization_endpoint", "token_endpoint", "jwks_uri"):
        p = urlparse(m.get(k, ""))
        if p.scheme != "https" or p.hostname != urlparse(issuer).hostname or p.port not in (None,443):
            raise HTTPException(400, "OIDC discovery endpoint origin mismatch")
        _safe_url(m[k])
    return m

def _provider(db, tenant):
    row = db.execute(text("SELECT id,issuer,client_id,client_secret_enc,enabled FROM tenant_oidc_providers WHERE tenant_id=:t"),
                     {"t":tenant}).mappings().first()
    if not row or not row["enabled"]: raise HTTPException(404, "Institutional SSO is not enabled")
    return row

def _admin(user, tenant):
    if user["role"] not in {"platform_admin","institution_admin"}: raise HTTPException(403,"Administrator required")
    if user["tenant"] != tenant and user["role"] != "platform_admin": raise HTTPException(403,"Cross-tenant access forbidden")

@router.put("/{tenant_id}/provider")
def configure(tenant_id: str, data: ProviderIn, user=Depends(current_user)):
    _admin(user, tenant_id)
    issuer = str(data.issuer).rstrip("/")
    _discovery(issuer)
    encrypted = _crypt(data.client_secret, tenant_id, "client-secret")
    with db_session(tenant_id) as db:
        db.execute(text("""INSERT INTO tenant_oidc_providers(id,tenant_id,issuer,client_id,client_secret_enc,enabled)
          VALUES (:id,:t,:issuer,:client,:secret,:enabled)
          ON CONFLICT(tenant_id) DO UPDATE SET issuer=EXCLUDED.issuer,client_id=EXCLUDED.client_id,
          client_secret_enc=EXCLUDED.client_secret_enc,enabled=EXCLUDED.enabled,updated_at=now()"""),
          {"id":str(uuid4()),"t":tenant_id,"issuer":issuer,"client":data.client_id,"secret":encrypted,"enabled":data.enabled})
        audit_event("auth.sso.oidc.provider_configured",user["sub"],tenant_id,
                    {"enabled":data.enabled,"issuer_host":urlparse(issuer).hostname},db=db)
    return {"status":"configured","enabled":data.enabled}

@router.get("/{tenant_id}/provider")
def status(tenant_id: str, user=Depends(current_user)):
    _admin(user,tenant_id)
    with db_session(tenant_id) as db:
        row=db.execute(text("SELECT issuer,client_id,enabled FROM tenant_oidc_providers WHERE tenant_id=:t"),{"t":tenant_id}).mappings().first()
    return {"configured":bool(row),**(dict(row) if row else {})}

@router.post("/{tenant_id}/disable")
def disable(tenant_id: str, user=Depends(current_user)):
    _admin(user,tenant_id)
    with db_session(tenant_id) as db:
        db.execute(text("UPDATE tenant_oidc_providers SET enabled=false,updated_at=now() WHERE tenant_id=:t"),{"t":tenant_id})
        audit_event("auth.sso.oidc.provider_disabled",user["sub"],tenant_id,{},db=db)
    return {"status":"disabled"}

@router.get("/{tenant_id}/start")
def start(tenant_id: str):
    with db_session(tenant_id) as db:
        p=_provider(db,tenant_id); m=_discovery(p["issuer"])
        raw_state=secrets.token_urlsafe(32); state=tenant_id+"."+raw_state
        nonce=secrets.token_urlsafe(32); verifier=secrets.token_urlsafe(64); txid=str(uuid4())
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        db.execute(text("""INSERT INTO oidc_login_transactions(id,tenant_id,provider_id,state_hash,nonce,verifier_enc,expires_at)
          VALUES (:id,:t,:p,:s,:n,:v,:e)"""),
          {"id":txid,"t":tenant_id,"p":p["id"],"s":hashlib.sha256(state.encode()).hexdigest(),"n":nonce,
           "v":_crypt(verifier,tenant_id,"pkce:"+txid),"e":datetime.now(timezone.utc)+TTL})
        audit_event("auth.sso.oidc.login_started","anonymous",tenant_id,{"provider_id":p["id"]},db=db)
    callback=settings.oidc_callback_url
    if not callback or (settings.environment=="production" and not callback.startswith("https://")):
        raise HTTPException(503,"OIDC_CALLBACK_URL must be configured with HTTPS in production")
    q=urlencode({"client_id":p["client_id"],"response_type":"code","scope":"openid email profile",
       "redirect_uri":callback,"state":state,"nonce":nonce,"code_challenge":challenge,"code_challenge_method":"S256"})
    return {"authorization_url":m["authorization_endpoint"]+"?"+q,"expires_in":300}

@router.get("/callback")
def callback(code: str=Query(min_length=1,max_length=4096), state: str=Query(min_length=10,max_length=256)):
    try:
        tenant,_=state.split(".",1)
        if not tenant or len(tenant)>64 or not tenant.replace("-","").replace("_","").isalnum(): raise ValueError()
    except Exception as exc: raise HTTPException(400,"Invalid OIDC state") from exc
    with db_session(tenant) as db:
        tx=db.execute(text("""SELECT id,provider_id,nonce,verifier_enc FROM oidc_login_transactions
          WHERE tenant_id=:t AND state_hash=:s AND used_at IS NULL AND expires_at>now() FOR UPDATE"""),
          {"t":tenant,"s":hashlib.sha256(state.encode()).hexdigest()}).mappings().first()
        if not tx: raise HTTPException(400,"OIDC transaction invalid, expired or replayed")
        p=_provider(db,tenant)
        if p["id"]!=tx["provider_id"]: raise HTTPException(400,"OIDC provider changed during login")
        db.execute(text("UPDATE oidc_login_transactions SET used_at=now() WHERE id=:id"),{"id":tx["id"]})
        verifier=_crypt(tx["verifier_enc"],tenant,"pkce:"+tx["id"],True); nonce=tx["nonce"]
        metadata=_discovery(p["issuer"]); client_secret=_crypt(p["client_secret_enc"],tenant,"client-secret",True)
    try:
        with httpx.Client(timeout=TIMEOUT,follow_redirects=False) as c:
            r=c.post(metadata["token_endpoint"],data={"grant_type":"authorization_code","code":code,
              "redirect_uri":settings.oidc_callback_url,"client_id":p["client_id"],"client_secret":client_secret,
              "code_verifier":verifier},headers={"Accept":"application/json"})
            r.raise_for_status(); tokens=r.json()
        token=tokens["id_token"]; jwks=_get_json(metadata["jwks_uri"]).get("keys",[])
        if not isinstance(jwks,list) or len(jwks)>50: raise ValueError()
        header=jwt.get_unverified_header(token)
        if header.get("alg") not in ALGORITHMS or not header.get("kid"): raise ValueError()
        found=[k for k in jwks if k.get("kid")==header["kid"]]
        if len(found)!=1: raise ValueError()
        key=jwt.PyJWK.from_dict(found[0],algorithm=header["alg"]).key
        claims=jwt.decode(token,key,algorithms=[header["alg"]],issuer=p["issuer"],audience=p["client_id"],
          options={"require":["iss","sub","aud","exp","iat","nonce","email","email_verified"]},leeway=60)
        if claims["nonce"]!=nonce or claims["email_verified"] is not True: raise ValueError()
        if isinstance(claims["aud"],list) and len(claims["aud"])>1 and claims.get("azp")!=p["client_id"]: raise ValueError()
        email=claims["email"].strip().lower(); subject=claims["sub"]
        if not email or len(email)>320 or not subject or len(subject)>255: raise ValueError()
    except Exception as exc: raise HTTPException(401,"OIDC authentication failed") from exc
    with db_session(tenant) as db:
        user=db.execute(text("""SELECT id,email,role,tenant_id,active,mfa_enabled FROM users
          WHERE lower(email)=:email AND tenant_id=:t"""),{"email":email,"t":tenant}).mappings().first()
        if not user or not user["active"]:
            audit_event("auth.sso.oidc.account_not_mapped","anonymous",tenant,
              {"email_hash":hashlib.sha256(email.encode()).hexdigest()},db=db)
            raise HTTPException(403,"SSO account is not provisioned for this institution")
        if not user["mfa_enabled"]:
            audit_event("auth.sso.oidc.local_mfa_required",user["id"],tenant,{},db=db)
            raise HTTPException(403,"Enable local authenticator MFA before using SSO")
        challenge_id=str(uuid4())
        challenge=jwt.encode({"sub":user["id"],"tenant":tenant,"purpose":"oidc_mfa","jti":challenge_id,
          "identity_hash":hashlib.sha256(subject.encode()).hexdigest(),
          "exp":datetime.now(timezone.utc)+timedelta(minutes=5),"iat":datetime.now(timezone.utc)},
          settings.jwt_secret,algorithm="HS256")
        db.execute(text("""INSERT INTO oidc_mfa_challenges
          (id,tenant_id,user_id,challenge_hash,expires_at)
          VALUES (:id,:tenant,:user,:hash,now()+interval '5 minutes')"""),
          {"id":challenge_id,"tenant":tenant,"user":user["id"],
           "hash":hashlib.sha256(challenge.encode()).hexdigest()})
        audit_event("auth.sso.oidc.identity_verified",user["id"],tenant,{"provider_id":p["id"],"mfa_required":True},db=db)
    return {"mfa_required":True,"mfa_challenge":challenge,"expires_in":300}

def _totp_counter(secret: str, otp: str, now: datetime) -> int | None:
    """Return the matching TOTP counter; the caller must atomically consume it."""
    totp = pyotp.TOTP(secret)
    current = totp.timecode(now)
    for counter in (current, current - 1, current + 1):
        if counter >= 0 and hmac.compare_digest(totp.generate_otp(counter), otp):
            return counter
    return None


@router.post("/mfa/complete")
def complete_mfa(data: MfaIn):
    if bool(data.otp) == bool(data.recovery_code):
        raise HTTPException(422, "Provide exactly one MFA method")
    try:
        claims=jwt.decode(data.challenge,settings.jwt_secret,algorithms=["HS256"],
          options={"require":["sub","tenant","purpose","exp","iat","jti"]})
        if claims.get("purpose")!="oidc_mfa": raise ValueError()
        tenant=str(claims["tenant"]); uid=str(claims["sub"]); challenge_id=str(claims["jti"])
    except Exception as exc: raise HTTPException(401,"Invalid or expired SSO MFA challenge") from exc

    invalid = False
    result = None
    with db_session(tenant) as db:
        challenge_row=db.execute(text("""SELECT id,attempts FROM oidc_mfa_challenges
          WHERE id=:id AND tenant_id=:t AND user_id=:u AND challenge_hash=:h
          AND used_at IS NULL AND expires_at>now() AND attempts<5 FOR UPDATE"""),
          {"id":challenge_id,"t":tenant,"u":uid,
           "h":hashlib.sha256(data.challenge.encode()).hexdigest()}).mappings().first()
        if not challenge_row:
            raise HTTPException(401,"SSO MFA challenge was already used, expired or locked")
        u=db.execute(text("""SELECT id,email,role,active,mfa_enabled,mfa_secret,mfa_last_totp_counter
          FROM users WHERE id=:u AND tenant_id=:t FOR UPDATE"""),{"u":uid,"t":tenant}).mappings().first()
        if not u or not u["active"] or not u["mfa_enabled"]:
            raise HTTPException(401,"SSO account unavailable")

        valid = False
        if data.otp:
            try:
                secret = decrypt_mfa_secret(u["mfa_secret"])
                counter = _totp_counter(secret, data.otp, datetime.now(timezone.utc))
            except Exception:
                counter = None
            if counter is not None:
                consumed = db.execute(text("""UPDATE users SET mfa_last_totp_counter=:counter
                  WHERE id=:u AND tenant_id=:t
                    AND (mfa_last_totp_counter IS NULL OR mfa_last_totp_counter<:counter)
                  RETURNING id"""),{"counter":counter,"u":uid,"t":tenant}).first()
                valid = consumed is not None
        else:
            used=db.execute(text("""DELETE FROM mfa_recovery_codes WHERE tenant_id=:t AND user_id=:u
              AND code_hash=:h AND used_at IS NULL RETURNING id"""),
              {"t":tenant,"u":uid,"h":hashlib.sha256(data.recovery_code.strip().encode()).hexdigest()}).first()
            valid = used is not None
            if valid:
                audit_event("auth.mfa.recovery_code_used",uid,tenant,{"source":"oidc_sso"},db=db)

        if not valid:
            db.execute(text("""UPDATE oidc_mfa_challenges
              SET attempts=attempts+1, used_at=CASE WHEN attempts+1>=5 THEN now() ELSE used_at END
              WHERE id=:id AND tenant_id=:t"""),{"id":challenge_id,"t":tenant})
            audit_event("auth.sso.oidc.mfa_failed",uid,tenant,{"attempt":int(challenge_row["attempts"])+1},db=db)
            invalid = True
        else:
            db.execute(text("UPDATE oidc_mfa_challenges SET used_at=now() WHERE id=:id AND tenant_id=:t"),
                       {"id":challenge_id,"t":tenant})
            sid=str(uuid4()); refresh=new_refresh_token(tenant)
            db.execute(text("""INSERT INTO user_sessions(id,user_id,tenant_id,refresh_token_hash,expires_at)
              VALUES (:id,:u,:t,:h,:e)"""),{"id":sid,"u":uid,"t":tenant,"h":token_hash(refresh),
              "e":datetime.now(timezone.utc)+timedelta(days=settings.refresh_token_days)})
            audit_event("auth.sso.oidc.login_completed",uid,tenant,{"mfa":True},db=db)
            result = {"access_token":issue_token(uid,u["role"],tenant,sid),"refresh_token":refresh,
              "token_type":"bearer","expires_in":settings.access_token_minutes*60,
              "role":u["role"],"tenant_id":tenant}
    if invalid:
        raise HTTPException(401,"Invalid or previously used MFA code")
    return result
