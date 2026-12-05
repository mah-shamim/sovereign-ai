"""Tenant-scoped SAML 2.0 SP-initiated SSO with signed assertion and replay validation."""
import base64, hashlib, re, secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse
from uuid import uuid4
import jwt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import APIRouter, Depends, Form, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import text
from onelogin.saml2.auth import OneLogin_Saml2_Auth
from onelogin.saml2.idp_metadata_parser import OneLogin_Saml2_IdPMetadataParser
from onelogin.saml2.settings import OneLogin_Saml2_Settings
from app.core.audit import audit_event
from app.core.config import settings
from app.core.db import db_session
from app.core.security import current_user

router = APIRouter(prefix="/auth/sso/saml", tags=["enterprise-sso"])
MAX_METADATA_BYTES = 1_000_000
MAX_SAML_RESPONSE_CHARS = 2_000_000
TTL = timedelta(minutes=5)

class SamlProviderIn(BaseModel):
    idp_metadata_xml: str = Field(min_length=100, max_length=MAX_METADATA_BYTES)
    email_attribute: str = Field(default="email", min_length=1, max_length=255)
    enabled: bool = True

def _admin(user, tenant):
    if user["role"] not in {"platform_admin", "institution_admin"}:
        raise HTTPException(403, "Administrator required")
    if user["tenant"] != tenant and user["role"] != "platform_admin":
        raise HTTPException(403, "Cross-tenant access forbidden")

def _key():
    try:
        key = base64.b64decode(settings.saml_encryption_key, validate=True)
        if len(key) != 32: raise ValueError()
        return key
    except Exception as exc:
        raise HTTPException(503, "SAML encryption key is not configured") from exc

def _encrypt(value, tenant, decrypt=False):
    aad = f"sovereign-ai:saml:v1:{tenant}:idp-metadata".encode()
    try:
        aes = AESGCM(_key())
        if decrypt:
            raw = base64.b64decode(value, validate=True)
            return aes.decrypt(raw[:12], raw[12:], aad).decode()
        nonce = secrets.token_bytes(12)
        return base64.b64encode(nonce + aes.encrypt(nonce, value.encode(), aad)).decode()
    except HTTPException: raise
    except Exception as exc: raise HTTPException(503, "SAML metadata encryption failure") from exc

def _parse_metadata(xml):
    if len(xml.encode("utf-8")) > MAX_METADATA_BYTES or re.search(r"<!\s*(DOCTYPE|ENTITY)", xml, re.I):
        raise HTTPException(400, "SAML metadata is too large or contains forbidden declarations")
    try:
        parsed = OneLogin_Saml2_IdPMetadataParser.parse(xml)
        idp = parsed.get("idp", parsed)
        sso = idp.get("singleSignOnService", {})
        endpoint = urlparse(sso.get("url", ""))
        if not idp.get("entityId") or not sso.get("url") or not idp.get("x509cert"):
            raise ValueError()
        if endpoint.scheme != "https" or not endpoint.hostname or endpoint.username or endpoint.password or endpoint.port not in (None, 443):
            raise ValueError()
        return parsed
    except HTTPException: raise
    except Exception as exc:
        raise HTTPException(400, "Invalid SAML IdP metadata; HTTPS SSO endpoint and signing certificate are required") from exc

def _provider(db, tenant):
    row = db.execute(text("""SELECT id,idp_metadata_enc,email_attribute,enabled
      FROM tenant_saml_providers WHERE tenant_id=:t"""), {"t": tenant}).mappings().first()
    if not row or not row["enabled"]:
        raise HTTPException(404, "Institutional SAML SSO is not enabled")
    return row

def _settings(tenant, metadata_ciphertext):
    parsed = _parse_metadata(_encrypt(metadata_ciphertext, tenant, True))
    idp = parsed.get("idp", parsed)
    data = {
        "strict": True, "debug": False,
        "sp": {
            "entityId": settings.saml_sp_entity_id,
            "assertionConsumerService": {"url": settings.saml_acs_url,
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"},
            "singleLogoutService": {"url": settings.saml_slo_url or settings.saml_acs_url,
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"},
            "x509cert": "", "privateKey": "",
        },
        "idp": idp,
        "security": {
            "authnRequestsSigned": False, "logoutRequestSigned": False,
            "logoutResponseSigned": False, "wantMessagesSigned": False,
            "wantAssertionsSigned": True, "wantAssertionsEncrypted": False,
            "wantNameId": True, "wantNameIdEncrypted": False,
            "requestedAuthnContext": False,
            "rejectUnsolicitedResponsesWithInResponseTo": True,
        },
    }
    try:
        validator = OneLogin_Saml2_Settings(settings=data)
        if validator.check_settings(): raise ValueError()
        return data
    except Exception as exc:
        raise HTTPException(503, "SAML service provider settings are invalid") from exc

def _request_data():
    parsed = urlparse(settings.saml_acs_url)
    return {"https": "on", "http_host": parsed.netloc, "script_name": parsed.path,
            "get_data": {}, "post_data": {}}

@router.put("/{tenant_id}/provider")
def configure(tenant_id: str, data: SamlProviderIn, user=Depends(current_user)):
    _admin(user, tenant_id)
    _parse_metadata(data.idp_metadata_xml)
    with db_session(tenant_id) as db:
        db.execute(text("""INSERT INTO tenant_saml_providers
          (id,tenant_id,idp_metadata_enc,email_attribute,enabled)
          VALUES (:id,:t,:metadata,:attribute,:enabled)
          ON CONFLICT(tenant_id) DO UPDATE SET idp_metadata_enc=EXCLUDED.idp_metadata_enc,
          email_attribute=EXCLUDED.email_attribute,enabled=EXCLUDED.enabled,updated_at=now()"""),
          {"id": str(uuid4()), "t": tenant_id, "metadata": _encrypt(data.idp_metadata_xml, tenant_id),
           "attribute": data.email_attribute, "enabled": data.enabled})
        audit_event("auth.sso.saml.provider_configured", user["sub"], tenant_id,
                    {"enabled": data.enabled}, db=db)
    return {"status": "configured", "enabled": data.enabled}

@router.get("/{tenant_id}/provider")
def status(tenant_id: str, user=Depends(current_user)):
    _admin(user, tenant_id)
    with db_session(tenant_id) as db:
        row = db.execute(text("""SELECT enabled,email_attribute,created_at,updated_at
          FROM tenant_saml_providers WHERE tenant_id=:t"""), {"t": tenant_id}).mappings().first()
    return {"configured": bool(row), **(dict(row) if row else {})}

@router.post("/{tenant_id}/disable")
def disable(tenant_id: str, user=Depends(current_user)):
    _admin(user, tenant_id)
    with db_session(tenant_id) as db:
        db.execute(text("UPDATE tenant_saml_providers SET enabled=false,updated_at=now() WHERE tenant_id=:t"), {"t": tenant_id})
        audit_event("auth.sso.saml.provider_disabled", user["sub"], tenant_id, {}, db=db)
    return {"status": "disabled"}

@router.get("/{tenant_id}/metadata")
def metadata(tenant_id: str):
    with db_session(tenant_id) as db:
        provider = _provider(db, tenant_id)
        data = _settings(tenant_id, provider["idp_metadata_enc"])
    try:
        validator = OneLogin_Saml2_Settings(settings=data)
        xml = validator.get_sp_metadata()
        if validator.validate_metadata(xml): raise ValueError()
        return Response(content=xml, media_type="application/samlmetadata+xml")
    except Exception as exc:
        raise HTTPException(503, "Unable to generate SAML service-provider metadata") from exc

@router.get("/{tenant_id}/start")
def start(tenant_id: str):
    if not settings.saml_acs_url or not settings.saml_sp_entity_id:
        raise HTTPException(503, "SAML SP entity ID and ACS URL are not configured")
    with db_session(tenant_id) as db:
        provider = _provider(db, tenant_id)
        data = _settings(tenant_id, provider["idp_metadata_enc"])
        relay = tenant_id + "." + secrets.token_urlsafe(32)
        auth = OneLogin_Saml2_Auth(_request_data(), old_settings=data)
        redirect_url = auth.login(return_to=relay)
        request_id = auth.get_last_request_id()
        if not request_id or not redirect_url: raise HTTPException(503, "Unable to initiate SAML authentication")
        db.execute(text("""INSERT INTO saml_login_transactions
          (id,tenant_id,request_id,relay_state_hash,expires_at)
          VALUES (:id,:t,:request,:relay,:expires)"""),
          {"id": str(uuid4()), "t": tenant_id, "request": request_id,
           "relay": hashlib.sha256(relay.encode()).hexdigest(),
           "expires": datetime.now(timezone.utc) + TTL})
        audit_event("auth.sso.saml.login_started", "anonymous", tenant_id, {}, db=db)
    return {"redirect_url": redirect_url, "expires_in": 300}

@router.post("/acs")
def assertion_consumer(saml_response: str = Form(..., alias="SAMLResponse"),
                       relay_state: str = Form(..., alias="RelayState")):
    if len(saml_response) > MAX_SAML_RESPONSE_CHARS or len(relay_state) > 256:
        raise HTTPException(413, "SAML response exceeds the permitted size")
    try:
        tenant, _ = relay_state.split(".", 1)
        if not tenant or len(tenant) > 64 or not tenant.replace("-", "").replace("_", "").isalnum(): raise ValueError()
    except Exception as exc: raise HTTPException(400, "Invalid SAML RelayState") from exc
    with db_session(tenant) as db:
        tx = db.execute(text("""SELECT id,request_id FROM saml_login_transactions
          WHERE tenant_id=:t AND relay_state_hash=:relay AND used_at IS NULL
          AND expires_at>now() FOR UPDATE"""),
          {"t": tenant, "relay": hashlib.sha256(relay_state.encode()).hexdigest()}).mappings().first()
        if not tx: raise HTTPException(400, "SAML transaction is invalid, expired or replayed")
        provider = _provider(db, tenant)
        data = _settings(tenant, provider["idp_metadata_enc"])
        request_data = _request_data()
        request_data["post_data"] = {"SAMLResponse": saml_response, "RelayState": relay_state}
        auth = OneLogin_Saml2_Auth(request_data, old_settings=data)
        try:
            auth.process_response(request_id=tx["request_id"])
            if auth.get_errors() or not auth.is_authenticated(): raise ValueError("SAML response rejected")
            assertion_id = auth.get_last_assertion_id()
            if not assertion_id: raise ValueError("Missing assertion ID")
            db.execute(text("UPDATE saml_login_transactions SET used_at=now() WHERE id=:id"), {"id": tx["id"]})
            db.execute(text("""INSERT INTO saml_assertion_replays
              (id,tenant_id,assertion_id_hash,expires_at)
              VALUES (:id,:t,:hash,now()+interval '10 minutes')"""),
              {"id": str(uuid4()), "t": tenant, "hash": hashlib.sha256(assertion_id.encode()).hexdigest()})
        except Exception as exc:
            audit_event("auth.sso.saml.assertion_rejected", "anonymous", tenant, {}, db=db)
            raise HTTPException(401, "SAML assertion validation failed") from exc
        attributes = auth.get_attributes()
        values = attributes.get(provider["email_attribute"], [])
        email = str(values[0] if values else auth.get_nameid() or "").strip().lower()
        if not email or len(email) > 320 or "@" not in email:
            raise HTTPException(401, "SAML identity does not contain a usable email attribute")
        user = db.execute(text("""SELECT id,email,role,active,mfa_enabled FROM users
          WHERE lower(email)=:email AND tenant_id=:t"""), {"email": email, "t": tenant}).mappings().first()
        if not user or not user["active"] or not user["mfa_enabled"]:
            audit_event("auth.sso.saml.account_not_mapped", "anonymous", tenant,
                        {"email_hash": hashlib.sha256(email.encode()).hexdigest()}, db=db)
            raise HTTPException(403, "SSO account is not provisioned or local MFA is not enabled")
        challenge_id = str(uuid4())
        challenge = jwt.encode({"sub": user["id"], "tenant": tenant, "purpose": "oidc_mfa",
            "jti": challenge_id, "exp": datetime.now(timezone.utc) + TTL,
            "iat": datetime.now(timezone.utc)}, settings.jwt_secret, algorithm="HS256")
        db.execute(text("""INSERT INTO oidc_mfa_challenges
          (id,tenant_id,user_id,challenge_hash,expires_at)
          VALUES (:id,:tenant,:user,:hash,now()+interval '5 minutes')"""),
          {"id": challenge_id, "tenant": tenant, "user": user["id"],
           "hash": hashlib.sha256(challenge.encode()).hexdigest()})
        audit_event("auth.sso.saml.identity_verified", user["id"], tenant, {"mfa_required": True}, db=db)
    return {"mfa_required": True, "mfa_challenge": challenge, "expires_in": 300}
