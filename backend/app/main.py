from datetime import datetime, timedelta, timezone
from uuid import uuid4
import json
import hashlib
import secrets
from urllib.parse import urlencode
import os
import time

import pyotp
from fastapi import FastAPI, Depends, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from sqlalchemy import text

from app.core.config import settings
from app.core.db import db_session
from app.core.security import (
    hash_password, verify_password, issue_token, current_user, require_permissions,
    new_refresh_token, refresh_tenant, token_hash, verify_totp, encrypt_mfa_secret,
)
from app.core.audit import audit_event
from app.core.audit_verify import verify_audit_rows
from app.core.audit_export_signature import sign_audit_export
from app.core.http_metrics import http_metrics
from app.core.login_guard import is_login_limited, record_login_failure, clear_login_failures
from app.core.password_reset import (
    request_keys, completion_key, record_attempts,
    REQUEST_LIMIT, COMPLETE_LIMIT,
)
from app.services.email_outbox import encrypt_email_payload, is_configured
from app.models import LoginIn, RefreshIn, ChatIn, DocumentIn, TransactionIn, AlertDecision, ApprovalCreate, ApprovalDecision, MfaConfirmIn, RecoveryCodeRegenerateIn, PasswordResetRequestIn, PasswordResetCompleteIn
from app.ai.providers import provider
from app.ai.rag import retrieve_async, build_rag_messages
from app.services.risk import score_transaction
from app.routers.ai_platform import router as ai_platform_router
from app.routers.business_domains import router as business_domains_router
from app.routers.sso import router as sso_router
from app.routers.saml_sso import router as saml_sso_router
from app.routers.sanctions import router as sanctions_router
from app.routers.admin_users import router as admin_users_router
from app.routers.data_collection import router as data_collection_router

app = FastAPI(title=settings.app_name, version="0.2.0", description="Private, multi-institution AI platform")

from pydantic import BaseModel, Field

class PasswordChangeIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=16, max_length=200)

app.include_router(ai_platform_router)
app.include_router(business_domains_router)
app.include_router(sso_router, prefix=settings.api_prefix)
app.include_router(saml_sso_router, prefix=settings.api_prefix)
app.include_router(sanctions_router)
app.include_router(admin_users_router, prefix=settings.api_prefix)
app.include_router(data_collection_router)
app.add_middleware(
    CORSMiddleware, allow_origins=list(settings.cors_origins), allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)

@app.middleware("http")
async def collect_http_metrics(request: Request, call_next):
    started = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        if request.url.path != "/metrics":
            route = request.scope.get("route")
            # Never use the raw URL as a metric label.
            route_template = getattr(route, "path", None) or "__unmatched__"
            http_metrics.observe(
                request.method, route_template, status_code,
                time.perf_counter() - started,
            )


@app.get("/metrics", include_in_schema=False)
def metrics_endpoint(request: Request):
    expected = os.getenv("METRICS_BEARER_TOKEN", "").strip()
    if not expected:
        raise HTTPException(404, "Not found")
    supplied = request.headers.get("authorization", "")
    if not secrets.compare_digest(supplied, "Bearer " + expected):
        raise HTTPException(401, "Unauthorized", headers={"WWW-Authenticate": "Bearer"})
    return PlainTextResponse(http_metrics.render(), media_type="text/plain; version=0.0.4; charset=utf-8")

@app.on_event("startup")
def startup():
    # Schema is managed exclusively by Alembic. Bootstrap is idempotent.
    tenant_id = settings.bootstrap_tenant_id
    with db_session() as db:
        db.execute(
            text("INSERT INTO tenants(id,name) VALUES (:id,:name) ON CONFLICT (id) DO NOTHING"),
            {"id": tenant_id, "name": settings.bootstrap_tenant_name},
        )
    with db_session(tenant_id) as db:
        row = db.execute(text("SELECT id FROM users WHERE lower(email)=lower(:e)"),
                         {"e": settings.bootstrap_admin_email}).first()
        if not row:
            user_id = str(uuid4())
            db.execute(text("""
                INSERT INTO users(id,email,password_hash,role,tenant_id,active)
                VALUES (:id,:email,:password,'platform_admin',:tenant,true)
            """), {"id": user_id, "email": settings.bootstrap_admin_email,
                    "password": hash_password(settings.bootstrap_admin_password), "tenant": tenant_id})
            role_id = db.execute(text("SELECT id FROM roles WHERE role_key='platform_admin' AND tenant_id IS NULL")).scalar_one()
            db.execute(text("INSERT INTO user_roles(user_id,role_id,tenant_id) VALUES (:u,:r,:tenant) ON CONFLICT DO NOTHING"),
                       {"u": user_id, "r": role_id, "tenant": tenant_id})

@app.get("/health")
def health():
    return {"status": "ok", "service": "sovereign-ai-api"}

def _session_pair(db, user):
    session_id = str(uuid4())
    refresh = new_refresh_token(user["tenant_id"])
    expires = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_days)
    db.execute(text("""
        INSERT INTO user_sessions(id,user_id,tenant_id,refresh_token_hash,expires_at)
        VALUES (:id,:uid,:tenant,:hash,:expires)
    """), {"id": session_id, "uid": user["id"], "tenant": user["tenant_id"],
           "hash": token_hash(refresh), "expires": expires})
    return {"access_token": issue_token(user["id"], user["role"], user["tenant_id"], session_id),
            "refresh_token": refresh, "token_type": "bearer", "expires_in": settings.access_token_minutes * 60}


@app.post(settings.api_prefix + "/auth/login")
def login(data: LoginIn, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    with db_session() as guard_db:
        if is_login_limited(guard_db, data.email, client_ip):
            raise HTTPException(429, "Too many login attempts. Try again after the lockout window.")
    # Credential lookup is the sole narrowly scoped exception to user-table tenant RLS.
    with db_session(auth_lookup=True) as db:
        row = db.execute(text("""
            SELECT id,email,password_hash,role,tenant_id,active,mfa_enabled,mfa_secret
            FROM users WHERE lower(email)=lower(:email)
        """), {"email": data.email}).mappings().first()
    if not row or not row["active"] or not verify_password(data.password, row["password_hash"]):
        with db_session() as guard_db:
            record_login_failure(guard_db, data.email, client_ip)
        raise HTTPException(401, "Invalid credentials")
    if row["mfa_enabled"] and not verify_totp(row["mfa_secret"], data.otp):
        recovery_ok = False
        if data.recovery_code:
            with db_session(row["tenant_id"]) as recovery_db:
                code_hash = hashlib.sha256(data.recovery_code.strip().encode()).hexdigest()
                consumed = recovery_db.execute(text("""DELETE FROM mfa_recovery_codes
                  WHERE tenant_id=:tenant AND user_id=:user AND code_hash=:hash
                    AND used_at IS NULL RETURNING id"""),
                  {"tenant": row["tenant_id"], "user": row["id"], "hash": code_hash}).first()
                recovery_ok = consumed is not None
                if recovery_ok:
                    audit_event("auth.mfa.recovery_code_used", row["id"], row["tenant_id"], {}, db=recovery_db)
        if not recovery_ok:
            with db_session() as guard_db:
                record_login_failure(guard_db, data.email, client_ip)
            raise HTTPException(401, "Invalid credentials")
    with db_session() as guard_db:
        clear_login_failures(guard_db, data.email, client_ip)
    with db_session(row["tenant_id"]) as db:
        pair = _session_pair(db, row)
        audit_event("auth.login", row["id"], row["tenant_id"], {"mfa": bool(row["mfa_enabled"])}, db=db)
        pair.update({"role": row["role"], "tenant_id": row["tenant_id"]})
        return pair

@app.post(settings.api_prefix + "/auth/refresh")
def refresh(data: RefreshIn):
    tenant = refresh_tenant(data.refresh_token)
    replay_detected = False
    pair = None
    with db_session(tenant) as db:
        row = db.execute(text("""
            SELECT s.id,s.user_id,s.tenant_id,s.expires_at,s.revoked_at,u.role,u.active
            FROM user_sessions s JOIN users u ON u.id=s.user_id
            WHERE s.refresh_token_hash=:hash AND s.tenant_id=:tenant
            FOR UPDATE
        """), {"hash": token_hash(data.refresh_token), "tenant": tenant}).mappings().first()
        if not row:
            consumed = db.execute(text("""
                SELECT session_id FROM user_session_refresh_history
                WHERE token_hash=:hash AND tenant_id=:tenant
            """), {"hash": token_hash(data.refresh_token), "tenant": tenant}).mappings().first()
            if consumed:
                db.execute(text("""
                    UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
                    WHERE id=:sid AND tenant_id=:tenant
                """), {"sid": consumed["session_id"], "tenant": tenant})
                audit_event("auth.refresh_replay_detected", "unknown", tenant,
                            {"session_id": consumed["session_id"], "session_revoked": True}, db=db)
                replay_detected = True
        else:
            if row["revoked_at"] is not None or row["expires_at"] <= datetime.now(timezone.utc) or not row["active"]:
                raise HTTPException(401, "Refresh token is invalid, expired or revoked")
            db.execute(text("""
                INSERT INTO user_session_refresh_history(id,tenant_id,session_id,token_hash)
                VALUES (:id,:tenant,:sid,:hash)
            """), {"id": str(uuid4()), "tenant": tenant, "sid": row["id"],
                   "hash": token_hash(data.refresh_token)})
            replacement = new_refresh_token(tenant)
            db.execute(text("UPDATE user_sessions SET refresh_token_hash=:hash,last_used_at=now() WHERE id=:id"),
                       {"hash": token_hash(replacement), "id": row["id"]})
            access = issue_token(row["user_id"], row["role"], tenant, row["id"])
            audit_event("auth.refresh", row["user_id"], tenant, {}, db=db)
            pair = {"access_token": access, "refresh_token": replacement, "token_type": "bearer",
                    "expires_in": settings.access_token_minutes * 60}
    # Raise only after the replay revocation transaction commits.
    if replay_detected or pair is None:
        raise HTTPException(401, "Refresh token is invalid, expired, revoked or replayed")
    return pair

@app.post(settings.api_prefix + "/auth/logout")
def logout(user=Depends(current_user)):
    with db_session(user["tenant"]) as db:
        db.execute(text("UPDATE user_sessions SET revoked_at=now() WHERE id=:id AND tenant_id=:tenant"),
                   {"id": user["sid"], "tenant": user["tenant"]})
        audit_event("auth.logout", user["sub"], user["tenant"], {}, db=db)
    return {"status": "logged_out"}



# Browser session bridge: refresh credentials are held only in an HttpOnly cookie.
SESSION_COOKIE = "sovereign_refresh"
SESSION_COOKIE_PATH = settings.api_prefix + "/auth/session"

def _session_cookie(response: Response, value: str, max_age: int):
    response.set_cookie(
        key=SESSION_COOKIE, value=value, max_age=max_age, httponly=True,
        secure=settings.environment == "production", samesite="lax",
        path=SESSION_COOKIE_PATH,
    )

def _clear_session_cookie(response: Response):
    response.delete_cookie(
        key=SESSION_COOKIE, httponly=True,
        secure=settings.environment == "production", samesite="lax",
        path=SESSION_COOKIE_PATH,
    )

def _check_session_origin(request: Request):
    origin = request.headers.get("origin")
    if origin and origin not in settings.cors_origins:
        raise HTTPException(403, "Untrusted browser origin")

@app.post(settings.api_prefix + "/auth/session/login")
def browser_session_login(data: LoginIn, request: Request, response: Response):
    _check_session_origin(request)
    pair = login(data, request)
    refresh_value = pair.pop("refresh_token")
    _session_cookie(response, refresh_value, settings.refresh_token_days * 86400)
    return pair

@app.post(settings.api_prefix + "/auth/session/refresh")
def browser_session_refresh(request: Request, response: Response):
    _check_session_origin(request)
    refresh_value = request.cookies.get(SESSION_COOKIE)
    if not refresh_value:
        raise HTTPException(401, "Browser session is missing or expired")
    pair = refresh(RefreshIn(refresh_token=refresh_value))
    _session_cookie(response, pair["refresh_token"], settings.refresh_token_days * 86400)
    pair.pop("refresh_token", None)
    return pair

@app.post(settings.api_prefix + "/auth/session/logout")
def browser_session_logout(request: Request, response: Response):
    _check_session_origin(request)
    refresh_value = request.cookies.get(SESSION_COOKIE)
    if refresh_value:
        tenant = refresh_tenant(refresh_value)
        with db_session(tenant) as db:
            row = db.execute(text("""
                SELECT id,user_id FROM user_sessions
                WHERE tenant_id=:tenant AND refresh_token_hash=:hash
                FOR UPDATE
            """), {"tenant": tenant, "hash": token_hash(refresh_value)}).mappings().first()
            if row:
                db.execute(text("""
                    UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
                    WHERE id=:id AND tenant_id=:tenant
                """), {"id": row["id"], "tenant": tenant})
                audit_event("auth.logout", row["user_id"], tenant, {"session_id": row["id"]}, db=db)
            else:
                # If this cookie was already rotated, revoke the associated session
                # family as a defensive response to a stale browser cookie.
                prior = db.execute(text("""
                    SELECT h.session_id,s.user_id FROM user_session_refresh_history h
                    JOIN user_sessions s ON s.id=h.session_id AND s.tenant_id=h.tenant_id
                    WHERE h.tenant_id=:tenant AND h.token_hash=:hash
                """), {"tenant": tenant, "hash": token_hash(refresh_value)}).mappings().first()
                if prior:
                    db.execute(text("""
                        UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
                        WHERE id=:id AND tenant_id=:tenant
                    """), {"id": prior["session_id"], "tenant": tenant})
                    audit_event("auth.logout_stale_cookie", prior["user_id"], tenant,
                                {"session_id": prior["session_id"]}, db=db)
    _clear_session_cookie(response)
    return {"status": "logged_out"}

@app.post(settings.api_prefix + "/auth/password/change")
def change_own_password(data: PasswordChangeIn, user=Depends(current_user)):
    with db_session(user["tenant"]) as db:
        row = db.execute(text("SELECT password_hash FROM users WHERE id=:id AND tenant_id=:tenant FOR UPDATE"),
                         {"id": user["sub"], "tenant": user["tenant"]}).mappings().first()
        if not row or not verify_password(data.current_password, row["password_hash"]):
            raise HTTPException(403, "Current password is incorrect")
        if verify_password(data.new_password, row["password_hash"]):
            raise HTTPException(422, "New password must be different from the current password")
        db.execute(text("UPDATE users SET password_hash=:password WHERE id=:id AND tenant_id=:tenant"),
                   {"password": hash_password(data.new_password), "id": user["sub"], "tenant": user["tenant"]})
        db.execute(text("UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now()) WHERE user_id=:id AND tenant_id=:tenant"),
                   {"id": user["sub"], "tenant": user["tenant"]})
        audit_event("auth.password_changed", user["sub"], user["tenant"], {"sessions_revoked": True}, db=db)
    return {"status": "password_changed", "message": "Password changed. Sign in again."}

@app.post(settings.api_prefix + "/auth/password/forgot", status_code=202)
def request_password_reset(data: PasswordResetRequestIn, request: Request):
    """Always return the same response; account existence is never disclosed."""
    client_ip = request.client.host if request.client else "unknown"
    keys = request_keys(str(data.email), client_ip)
    with db_session() as guard_db:
        if record_attempts(guard_db, list(keys), REQUEST_LIMIT):
            return {"message": "If the account exists, password reset instructions will be sent."}

    # This is a narrowly scoped pre-auth lookup, analogous to login credential lookup.
    with db_session(auth_lookup=True) as lookup_db:
        row = lookup_db.execute(text("""
            SELECT id,email,tenant_id,active FROM users
            WHERE lower(email)=lower(:email)
        """), {"email": str(data.email)}).mappings().first()

    delivery_ready = bool(
        settings.smtp_host and settings.smtp_from and settings.password_reset_url
        and is_configured()
    )
    if row and row["active"] and delivery_ready:
        raw_token = secrets.token_urlsafe(32)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=settings.password_reset_minutes)
        outbox_id = str(uuid4())
        reset_token_id = str(uuid4())
        separator = "&" if "?" in settings.password_reset_url else "?"
        reset_url = settings.password_reset_url + separator + urlencode({"token": raw_token})
        encrypted_payload = encrypt_email_payload(
            outbox_id, str(row["tenant_id"]),
            {"recipient": row["email"], "reset_url": reset_url},
        )
        with db_session(row["tenant_id"]) as db:
            db.execute(text("""
                UPDATE password_reset_tokens SET used_at=now()
                WHERE tenant_id=:tenant AND user_id=:user AND used_at IS NULL
            """), {"tenant": row["tenant_id"], "user": row["id"]})
            db.execute(text("""
                DELETE FROM password_reset_tokens
                WHERE tenant_id=:tenant AND expires_at < now() - interval '1 day'
            """), {"tenant": row["tenant_id"]})
            db.execute(text("""
                INSERT INTO password_reset_tokens
                  (id,tenant_id,user_id,token_hash,expires_at)
                VALUES (:id,:tenant,:user,:hash,:expires)
            """), {"id": reset_token_id, "tenant": row["tenant_id"], "user": row["id"],
                   "hash": token_hash(raw_token), "expires": expires_at})
            db.execute(text("""
                INSERT INTO email_outbox
                  (id,tenant_id,user_id,reset_token_id,payload_ciphertext,expires_at)
                VALUES (:id,:tenant,:user,:token_id,:payload,:expires)
            """), {"id": outbox_id, "tenant": row["tenant_id"],
                   "user": row["id"], "token_id": reset_token_id,
                   "payload": encrypted_payload, "expires": expires_at})
            audit_event("auth.password_reset.requested", row["id"], row["tenant_id"],
                        {"expires_in_minutes": settings.password_reset_minutes,
                         "email_outbox_id": outbox_id}, db=db)

    return {"message": "If the account exists, password reset instructions will be sent."}


@app.post(settings.api_prefix + "/auth/password/reset")
def complete_password_reset(data: PasswordResetCompleteIn, request: Request):
    client_ip = request.client.host if request.client else "unknown"
    key = completion_key(client_ip)
    with db_session() as guard_db:
        if record_attempts(guard_db, [key], COMPLETE_LIMIT):
            raise HTTPException(429, "Too many password reset attempts. Try again later.")

    # auth_lookup permits token-hash lookup before the tenant is known. Tenant
    # context is set immediately after resolving the one-time token.
    with db_session(auth_lookup=True) as db:
        row = db.execute(text("""
            SELECT id,tenant_id,user_id FROM password_reset_tokens
            WHERE token_hash=:hash AND used_at IS NULL AND expires_at > now()
            FOR UPDATE
        """), {"hash": token_hash(data.token)}).mappings().first()
        if not row:
            raise HTTPException(400, "Password reset link is invalid or expired.")

        db.execute(text("SELECT set_config('app.tenant_id', :tenant, true)"),
                   {"tenant": row["tenant_id"]})
        # End the cross-tenant pre-auth lookup exception before any tenant writes.
        db.execute(text("SELECT set_config('app.auth_lookup', 'false', true)"))
        user = db.execute(text("""
            SELECT id,active FROM users
            WHERE id=:user AND tenant_id=:tenant FOR UPDATE
        """), {"user": row["user_id"], "tenant": row["tenant_id"]}).mappings().first()
        if not user or not user["active"]:
            raise HTTPException(400, "Password reset link is invalid or expired.")

        consumed = db.execute(text("""
            UPDATE password_reset_tokens SET used_at=now()
            WHERE id=:id AND tenant_id=:tenant AND used_at IS NULL AND expires_at > now()
            RETURNING id
        """), {"id": row["id"], "tenant": row["tenant_id"]}).first()
        if not consumed:
            raise HTTPException(400, "Password reset link is invalid or expired.")

        db.execute(text("""
            UPDATE users SET password_hash=:password
            WHERE id=:user AND tenant_id=:tenant
        """), {"password": hash_password(data.password), "user": row["user_id"],
               "tenant": row["tenant_id"]})
        db.execute(text("""
            UPDATE user_sessions SET revoked_at=COALESCE(revoked_at,now())
            WHERE user_id=:user AND tenant_id=:tenant
        """), {"user": row["user_id"], "tenant": row["tenant_id"]})
        db.execute(text("""
            UPDATE password_reset_tokens SET used_at=COALESCE(used_at,now())
            WHERE user_id=:user AND tenant_id=:tenant AND used_at IS NULL
        """), {"user": row["user_id"], "tenant": row["tenant_id"]})
        audit_event("auth.password_reset.completed", row["user_id"], row["tenant_id"],
                    {"sessions_revoked": True}, db=db)

    return {"status": "password_reset", "message": "Password updated. Please sign in again."}

@app.post(settings.api_prefix + "/auth/mfa/enroll")
def mfa_enroll(user=Depends(current_user)):
    secret = pyotp.random_base32()
    encrypted = encrypt_mfa_secret(secret)
    with db_session(user["tenant"]) as db:
        db.execute(text("UPDATE users SET mfa_pending_secret=:secret WHERE id=:id AND tenant_id=:tenant"),
                   {"secret": encrypted, "id": user["sub"], "tenant": user["tenant"]})
        audit_event("auth.mfa.enrollment_started", user["sub"], user["tenant"], {}, db=db)
    uri = pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name=settings.app_name)
    return {"secret": secret, "otpauth_uri": uri, "message": "Store this secret securely; confirm enrollment with the next endpoint."}

@app.post(settings.api_prefix + "/auth/mfa/confirm")
def mfa_confirm(data: MfaConfirmIn, user=Depends(current_user)):
    with db_session(user["tenant"]) as db:
        row = db.execute(text("SELECT mfa_pending_secret FROM users WHERE id=:id AND tenant_id=:tenant"),
                         {"id": user["sub"], "tenant": user["tenant"]}).mappings().first()
        if not row or not verify_totp(row["mfa_pending_secret"], data.otp):
            raise HTTPException(400, "Invalid MFA code or no pending enrollment")
        db.execute(text("UPDATE users SET mfa_secret=mfa_pending_secret,mfa_pending_secret=NULL,mfa_enabled=true WHERE id=:id"),
                   {"id": user["sub"]})
        audit_event("auth.mfa.enabled", user["sub"], user["tenant"], {}, db=db)
    return {"status": "mfa_enabled"}


@app.post(settings.api_prefix + "/auth/mfa/recovery-codes")
def regenerate_mfa_recovery_codes(data: RecoveryCodeRegenerateIn, user=Depends(current_user)):
    codes = [secrets.token_urlsafe(12) for _ in range(10)]
    with db_session(user["tenant"]) as db:
        row = db.execute(text("SELECT password_hash,mfa_enabled FROM users WHERE id=:id AND tenant_id=:tenant"),
                         {"id": user["sub"], "tenant": user["tenant"]}).mappings().first()
        if not row or not row["mfa_enabled"] or not verify_password(data.password, row["password_hash"]):
            raise HTTPException(403, "Valid password and enabled MFA are required")
        db.execute(text("DELETE FROM mfa_recovery_codes WHERE user_id=:user AND tenant_id=:tenant"),
                   {"user": user["sub"], "tenant": user["tenant"]})
        for code in codes:
            db.execute(text("""INSERT INTO mfa_recovery_codes(id,tenant_id,user_id,code_hash)
              VALUES (:id,:tenant,:user,:hash)"""),
              {"id": str(uuid4()), "tenant": user["tenant"], "user": user["sub"],
               "hash": hashlib.sha256(code.encode()).hexdigest()})
        audit_event("auth.mfa.recovery_codes_regenerated", user["sub"], user["tenant"],
                    {"count": len(codes)}, db=db)
    return {"codes": codes, "warning": "Shown once. Store offline; regenerating invalidates all previous codes."}

@app.get(settings.api_prefix + "/me")
def me(user=Depends(current_user)):
    return {"user_id": user["sub"], "email": user["email"], "role": user["role"],
            "tenant_id": user["tenant"], "permissions": sorted(user["permissions"])}

@app.post(settings.api_prefix + "/ai/chat")
async def chat(data: ChatIn, user=Depends(require_permissions("ai.chat"))):
    # Same tenant + per-document ACL filtered retrieval path as /ai/ask.
    with db_session(user["tenant"]) as db:
        chunks = await retrieve_async(db, user["tenant"], data.message, user["sub"], user["role"])
        audit_event("ai.chat", user["sub"], user["tenant"],
                    {"language": data.language, "source_count": len(chunks)}, db=db)
    context = "\n\n".join(
        f"[S{index}] Document: {item['title']}\n{item['content']}"
        for index, item in enumerate(chunks, start=1)
    )
    messages = build_rag_messages(data.message, context, data.language)
    answer = await provider.chat(messages)
    return {
        "answer": answer,
        "model": provider.chat_model,
        "grounding_documents": list(dict.fromkeys(item["title"] for item in chunks)),
        "sources": [
            {"citation": f"S{index}", "document_id": item["document_id"],
             "chunk_id": item["id"], "title": item["title"]}
            for index, item in enumerate(chunks, start=1)
        ],
    }

@app.post(settings.api_prefix + "/documents", status_code=202)
def add_document(data: DocumentIn, user=Depends(require_permissions("documents.write"))):
    # Text API and file uploads share one ACL-protected ingestion lifecycle.
    doc_id, job_id = str(uuid4()), str(uuid4())
    with db_session(user["tenant"]) as db:
        db.execute(text("""INSERT INTO ai_documents
          (id,tenant_id,title,content,created_by,processing_status)
          VALUES (:i,:t,:title,:c,:u,'queued')"""),
          {"i": doc_id, "t": user["tenant"], "title": data.title, "c": data.content, "u": user["sub"]})
        db.execute(text("""INSERT INTO document_acl
          (id,tenant_id,document_id,principal_type,principal_id,permission,granted_by)
          VALUES (:acl,:t,:i,'user',:u,'admin',:u)"""),
          {"acl": str(uuid4()), "t": user["tenant"], "i": doc_id, "u": user["sub"]})
        db.execute(text("""INSERT INTO document_ingestion_jobs(id,tenant_id,document_id,payload)
          VALUES (:job,:t,:i,'{}'::jsonb)"""),
          {"job": job_id, "t": user["tenant"], "i": doc_id})
        audit_event("documents.ingestion_queued", user["sub"], user["tenant"],
                    {"document_id": doc_id, "job_id": job_id}, db=db)
    return {"id": doc_id, "job_id": job_id, "status": "queued"}

@app.post(settings.api_prefix + "/financial/transactions/analyze")
def analyze_transaction(data: TransactionIn, user=Depends(require_permissions("fraud.analyze"))):
    score, reasons = score_transaction(data.model_dump())
    status = "review_required" if score >= 40 else "low_risk"
    alert_id = str(uuid4())
    with db_session(user["tenant"]) as db:
        if score >= 40:
            db.execute(text("""
                INSERT INTO financial_alerts(id,tenant_id,alert_type,reference_id,risk_score,status,explanation)
                VALUES (:i,:t,'transaction_review',:r,:s,'open',:e)
            """), {"i": alert_id, "t": user["tenant"], "r": data.transaction_id, "s": score, "e": "; ".join(reasons)})
        audit_event("financial.transaction_analyzed", user["sub"], user["tenant"],
                    {"reference": data.transaction_id, "score": score}, db=db)
    return {"transaction_id": data.transaction_id, "risk_score": score, "status": status,
            "reasons": reasons, "human_review_required": score >= 40,
            "decision_note": "Prototype heuristic; not a validated fraud decision."}

@app.get(settings.api_prefix + "/financial/alerts")
def alerts(user=Depends(require_permissions("fraud.alerts.read"))):
    with db_session(user["tenant"]) as db:
        rows = db.execute(text("""
            SELECT id,alert_type,reference_id,risk_score,status,explanation,created_at
            FROM financial_alerts WHERE tenant_id=:t ORDER BY created_at DESC LIMIT 100
        """), {"t": user["tenant"]}).mappings().all()
        return {"items": [dict(r) for r in rows]}

@app.patch(settings.api_prefix + "/financial/alerts/{alert_id}")
def update_alert(alert_id: str, data: AlertDecision, user=Depends(require_permissions("fraud.alerts.review"))):
    with db_session(user["tenant"]) as db:
        result = db.execute(text("UPDATE financial_alerts SET status=:s WHERE id=:i AND tenant_id=:t"),
                            {"s": data.status, "i": alert_id, "t": user["tenant"]})
        if result.rowcount != 1:
            raise HTTPException(404, "Alert not found")
        audit_event("financial.alert_status_changed", user["sub"], user["tenant"],
                    {"alert_id": alert_id, "status": data.status, "note": data.reviewer_note}, db=db)
    return {"id": alert_id, "status": data.status}

@app.get(settings.api_prefix + "/admin/overview")
def overview(user=Depends(require_permissions("admin.overview.read"))):
    with db_session(user["tenant"]) as db:
        count = db.execute(text("SELECT COUNT(*) FROM financial_alerts WHERE tenant_id=:t"), {"t": user["tenant"]}).scalar_one()
        docs = db.execute(text("SELECT COUNT(*) FROM ai_documents WHERE tenant_id=:t"), {"t": user["tenant"]}).scalar_one()
    return {"tenant_id": user["tenant"], "open_alerts": count, "knowledge_documents": docs}

@app.post(settings.api_prefix + "/approvals")
def create_approval(data: ApprovalCreate, user=Depends(require_permissions("approval.request"))):
    approval_id = str(uuid4())
    with db_session(user["tenant"]) as db:
        db.execute(text("""
            INSERT INTO approval_requests(id,tenant_id,requester_id,action_type,resource_type,resource_id,reason,payload,status)
            VALUES (:id,:tenant,:requester,:action,:rtype,:rid,:reason,CAST(:payload AS jsonb),'pending')
        """), {"id": approval_id, "tenant": user["tenant"], "requester": user["sub"],
              "action": data.action_type, "rtype": data.resource_type, "rid": data.resource_id,
              "reason": data.reason, "payload": json.dumps(data.payload, sort_keys=True)})
        audit_event("approval.requested", user["sub"], user["tenant"],
                    {"approval_id": approval_id, "action_type": data.action_type, "resource_type": data.resource_type}, db=db)
    return {"id": approval_id, "status": "pending"}

@app.get(settings.api_prefix + "/approvals")
def list_approvals(user=Depends(require_permissions("approval.read"))):
    with db_session(user["tenant"]) as db:
        rows = db.execute(text("""
            SELECT id,requester_id,action_type,resource_type,resource_id,reason,status,
                   created_at,expires_at,decided_at
            FROM approval_requests WHERE tenant_id=:tenant ORDER BY created_at DESC LIMIT 200
        """), {"tenant": user["tenant"]}).mappings().all()
    return {"items": [dict(row) for row in rows]}

@app.post(settings.api_prefix + "/approvals/{approval_id}/decision")
def decide_approval(approval_id: str, data: ApprovalDecision, user=Depends(require_permissions("approval.review"))):
    expired = False
    with db_session(user["tenant"]) as db:
        row = db.execute(text("""
            SELECT id,requester_id,status,action_type,expires_at FROM approval_requests
            WHERE id=:id AND tenant_id=:tenant FOR UPDATE
        """), {"id": approval_id, "tenant": user["tenant"]}).mappings().first()
        if not row:
            raise HTTPException(404, "Approval request not found")
        if row["requester_id"] == user["sub"]:
            raise HTTPException(403, "Maker-checker rule: requester cannot approve or reject their own request")
        if row["status"] != "pending":
            raise HTTPException(409, "Approval request is no longer pending")
        if row["expires_at"] <= datetime.now(timezone.utc):
            db.execute(text("UPDATE approval_requests SET status='expired' WHERE id=:id AND tenant_id=:tenant AND status='pending'"),
                       {"id": approval_id, "tenant": user["tenant"]})
            audit_event("approval.expired", user["sub"], user["tenant"],
                        {"approval_id": approval_id, "action_type": row["action_type"]}, db=db)
            expired = True
        else:
            db.execute(text("""
                INSERT INTO approval_decisions(id,tenant_id,approval_id,reviewer_id,decision,comments)
                VALUES (:id,:tenant,:approval,:reviewer,:decision,:comments)
            """), {"id": str(uuid4()), "tenant": user["tenant"], "approval": approval_id,
                  "reviewer": user["sub"], "decision": data.decision, "comments": data.comments})
            db.execute(text("UPDATE approval_requests SET status=:status,decided_at=now(),decided_by=:reviewer WHERE id=:id"),
                       {"status": data.decision, "reviewer": user["sub"], "id": approval_id})
            audit_event("approval.decided", user["sub"], user["tenant"],
                        {"approval_id": approval_id, "decision": data.decision, "action_type": row["action_type"]}, db=db)
    if expired:
        raise HTTPException(409, "Approval request has expired and can no longer be decided")
    return {"id": approval_id, "status": data.decision}

@app.get(settings.api_prefix + "/audit/verify")
def verify_audit_chain(user=Depends(require_permissions("audit.read"))):
    """Verify the complete tenant audit chain without changing audit records."""
    with db_session(user["tenant"]) as db:
        rows = db.execute(text("""
            SELECT id,tenant_id,actor,action,details,previous_hash,event_hash,request_id,created_at
            FROM audit_events WHERE tenant_id=:tenant ORDER BY id ASC
        """), {"tenant": user["tenant"]}).mappings().all()
    return verify_audit_rows(rows)


@app.get(settings.api_prefix + "/audit/events")
def audit_events(limit: int = 100, user=Depends(require_permissions("audit.read"))):
    if limit < 1 or limit > 500:
        raise HTTPException(422, "limit must be between 1 and 500")
    with db_session(user["tenant"]) as db:
        rows = db.execute(text("""
            SELECT id,actor,action,details,previous_hash,event_hash,request_id,created_at
            FROM audit_events WHERE tenant_id=:tenant ORDER BY id DESC LIMIT :limit
        """), {"tenant": user["tenant"], "limit": limit}).mappings().all()
    return {"items": [dict(row) for row in rows]}

@app.get(settings.api_prefix + "/audit/export")
def export_audit_events(after_id: int = 0, limit: int = 250,
                        user=Depends(require_permissions("audit.read"))):
    """Export a bounded, tenant-scoped page with a verifiable chain anchor."""
    if after_id < 0:
        raise HTTPException(422, "after_id must be zero or greater")
    if limit < 1 or limit > 500:
        raise HTTPException(422, "limit must be between 1 and 500")
    with db_session(user["tenant"]) as db:
        anchor = None
        if after_id:
            anchor = db.execute(text("""
                SELECT event_hash FROM audit_events
                WHERE tenant_id=:tenant AND id<=:after_id
                ORDER BY id DESC LIMIT 1
            """), {"tenant": user["tenant"], "after_id": after_id}).scalar()
        rows = db.execute(text("""
            SELECT id,tenant_id,actor,action,details,previous_hash,event_hash,request_id,created_at
            FROM audit_events WHERE tenant_id=:tenant AND id>:after_id
            ORDER BY id ASC LIMIT :fetch_limit
        """), {"tenant": user["tenant"], "after_id": after_id,
               "fetch_limit": limit + 1}).mappings().all()
    has_more = len(rows) > limit
    page = rows[:limit]
    events = []
    for row in page:
        item = dict(row)
        item["created_at"] = item["created_at"].isoformat() if item["created_at"] else None
        events.append(item)
    payload = {
        "format": "sovereign-ai-audit-export-v1",
        "tenant_id": user["tenant"],
        "after_id": after_id,
        "chain_anchor": anchor,
        "events": events,
        "has_more": has_more,
        "next_after_id": events[-1]["id"] if has_more and events else None,
    }
    if settings.audit_export_signing_private_key and settings.audit_export_signing_key_id:
        try:
            return sign_audit_export(
                payload, settings.audit_export_signing_private_key,
                settings.audit_export_signing_key_id,
            )
        except (ValueError, TypeError):
            raise HTTPException(503, "Audit export signing is misconfigured")
    return payload
