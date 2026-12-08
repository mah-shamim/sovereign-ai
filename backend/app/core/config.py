from dataclasses import dataclass
import base64
import os


@dataclass(frozen=True)
class Settings:
    app_name: str = os.getenv("APP_NAME", "Sovereign AI")
    environment: str = os.getenv("ENVIRONMENT", "development")
    api_prefix: str = os.getenv("API_PREFIX", "/api/v1")
    database_url: str = os.getenv("DATABASE_URL", "postgresql+psycopg://sovereign_app:change-me@db:5432/sovereign")
    migration_database_url: str = os.getenv("MIGRATION_DATABASE_URL", os.getenv("DATABASE_URL", ""))
    postgres_app_password: str = os.getenv("POSTGRES_APP_PASSWORD", "")
    jwt_secret: str = os.getenv("JWT_SECRET", "dev-only-change-this-secret")
    jwt_issuer: str = os.getenv("JWT_ISSUER", "sovereign-ai")
    access_token_minutes: int = int(os.getenv("ACCESS_TOKEN_MINUTES", "15"))
    refresh_token_days: int = int(os.getenv("REFRESH_TOKEN_DAYS", "7"))
    mfa_encryption_key: str = os.getenv("MFA_ENCRYPTION_KEY", "")
    mfa_encryption_keys: str = os.getenv("MFA_ENCRYPTION_KEYS", "")
    mfa_encryption_active_key_id: str = os.getenv("MFA_ENCRYPTION_ACTIVE_KEY_ID", "")
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_port: int = int(os.getenv("SMTP_PORT", "587"))
    smtp_username: str = os.getenv("SMTP_USERNAME", "")
    smtp_password: str = os.getenv("SMTP_PASSWORD", "")
    smtp_from: str = os.getenv("SMTP_FROM", "")
    smtp_use_ssl: bool = os.getenv("SMTP_USE_SSL", "false").lower() in {"1", "true", "yes"}
    email_outbox_encryption_key: str = os.getenv("EMAIL_OUTBOX_ENCRYPTION_KEY", "")
    oidc_encryption_key: str = os.getenv("OIDC_ENCRYPTION_KEY", "")
    oidc_callback_url: str = os.getenv("OIDC_CALLBACK_URL", "")
    oidc_allowed_hosts: tuple = tuple(x.strip().lower() for x in os.getenv("OIDC_ALLOWED_HOSTS", "").split(",") if x.strip())
    saml_encryption_key: str = os.getenv("SAML_ENCRYPTION_KEY", "")
    saml_sp_entity_id: str = os.getenv("SAML_SP_ENTITY_ID", "")
    saml_acs_url: str = os.getenv("SAML_ACS_URL", "")
    saml_slo_url: str = os.getenv("SAML_SLO_URL", "")
    audit_export_signing_private_key: str = os.getenv("AUDIT_EXPORT_SIGNING_PRIVATE_KEY", "")
    audit_export_signing_key_id: str = os.getenv("AUDIT_EXPORT_SIGNING_KEY_ID", "")
    audit_siem_webhook_url: str = os.getenv("AUDIT_SIEM_WEBHOOK_URL", "")
    password_reset_url: str = os.getenv("PASSWORD_RESET_URL", "")
    password_reset_minutes: int = int(os.getenv("PASSWORD_RESET_MINUTES", "30"))
    clamav_enabled: bool = os.getenv("CLAMAV_ENABLED", "false").lower() in {"1", "true", "yes"}
    clamav_host: str = os.getenv("CLAMAV_HOST", "clamav")
    clamav_port: int = int(os.getenv("CLAMAV_PORT", "3310"))
    clamav_timeout_seconds: float = float(os.getenv("CLAMAV_TIMEOUT_SECONDS", "8"))
    quarantine_storage_dir: str = os.getenv("QUARANTINE_STORAGE_DIR", "/var/lib/sovereign/quarantine")
    quarantine_encryption_key: str = os.getenv("QUARANTINE_ENCRYPTION_KEY", "")
    ollama_url: str = os.getenv("OLLAMA_URL", "http://ollama:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
    cors_origins: tuple = tuple(x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if x.strip())
    bootstrap_tenant_id: str = os.getenv("BOOTSTRAP_TENANT_ID", "demo-bank")
    bootstrap_tenant_name: str = os.getenv("BOOTSTRAP_TENANT_NAME", "Demo Financial Institution")
    bootstrap_admin_email: str = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "admin@example.com")
    bootstrap_admin_password: str = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "ChangeThis-Immediately-123!")


settings = Settings()
if settings.environment == "production":
    if settings.jwt_secret.startswith("dev-") or len(settings.jwt_secret) < 32:
        raise RuntimeError("Production requires a randomly generated JWT_SECRET of at least 32 characters.")
    if not settings.bootstrap_tenant_id or len(settings.bootstrap_tenant_id) > 64 or settings.bootstrap_tenant_id == "demo-bank":
        raise RuntimeError("Production requires a unique BOOTSTRAP_TENANT_ID (not demo-bank, max 64 characters).")
    if not settings.bootstrap_tenant_name.strip() or len(settings.bootstrap_tenant_name) > 200 or settings.bootstrap_tenant_name == "Demo Financial Institution":
        raise RuntimeError("Production requires a real BOOTSTRAP_TENANT_NAME (max 200 characters).")
    if settings.bootstrap_admin_email.strip().lower().endswith(("@example.local", "@example.com", "@example.net", "@example.org")):
        raise RuntimeError("Production requires a real BOOTSTRAP_ADMIN_EMAIL address.")
    if len(settings.bootstrap_admin_password) < 16 or settings.bootstrap_admin_password == "ChangeThis-Immediately-123!":
        raise RuntimeError("Production requires a unique BOOTSTRAP_ADMIN_PASSWORD (16+ characters).")
    if not settings.postgres_app_password or len(settings.postgres_app_password) < 24:
        raise RuntimeError("Production requires POSTGRES_APP_PASSWORD (24+ characters).")
    if not settings.clamav_enabled:
        raise RuntimeError("Production requires CLAMAV_ENABLED=true; document uploads must be scanned.")
    if not settings.smtp_host or not settings.smtp_from or not settings.password_reset_url.startswith("https://"):
        raise RuntimeError("Production requires SMTP_HOST, SMTP_FROM and an HTTPS PASSWORD_RESET_URL.")
    try:
        if len(base64.b64decode(settings.email_outbox_encryption_key, validate=True)) != 32:
            raise ValueError()
    except Exception:
        raise RuntimeError("Production requires EMAIL_OUTBOX_ENCRYPTION_KEY (base64-encoded 32-byte key).")
    if bool(settings.smtp_username) != bool(settings.smtp_password):
        raise RuntimeError("SMTP_USERNAME and SMTP_PASSWORD must be configured together.")
    if not 5 <= settings.password_reset_minutes <= 60:
        raise RuntimeError("PASSWORD_RESET_MINUTES must be between 5 and 60.")
    try:
        if settings.mfa_encryption_keys:
            import json
            keyring = json.loads(settings.mfa_encryption_keys)
            if not isinstance(keyring, dict) or not keyring:
                raise ValueError()
            for encoded_key in keyring.values():
                if len(base64.b64decode(encoded_key, validate=True)) != 32:
                    raise ValueError()
            if not settings.mfa_encryption_active_key_id or settings.mfa_encryption_active_key_id not in keyring:
                raise ValueError()
        elif len(base64.b64decode(settings.mfa_encryption_key, validate=True)) != 32:
            raise ValueError()
    except Exception:
        raise RuntimeError("Production requires a valid MFA key ring (MFA_ENCRYPTION_KEYS and MFA_ENCRYPTION_ACTIVE_KEY_ID) or legacy MFA_ENCRYPTION_KEY.")
    if settings.oidc_encryption_key or settings.oidc_callback_url:
        try:
            if len(base64.b64decode(settings.oidc_encryption_key, validate=True)) != 32:
                raise ValueError()
            if not settings.oidc_callback_url.startswith("https://") or not settings.oidc_allowed_hosts:
                raise ValueError()
        except Exception:
            raise RuntimeError("Production OIDC requires a dedicated OIDC_ENCRYPTION_KEY, HTTPS OIDC_CALLBACK_URL and OIDC_ALLOWED_HOSTS allowlist.")
    if settings.saml_encryption_key or settings.saml_sp_entity_id or settings.saml_acs_url:
        try:
            if len(base64.b64decode(settings.saml_encryption_key, validate=True)) != 32:
                raise ValueError()
            if not settings.saml_sp_entity_id or not settings.saml_acs_url.startswith("https://"):
                raise ValueError()
        except Exception:
            raise RuntimeError("Production SAML requires a dedicated SAML_ENCRYPTION_KEY, SAML_SP_ENTITY_ID and HTTPS SAML_ACS_URL.")
    try:
        if len(base64.b64decode(settings.quarantine_encryption_key, validate=True)) != 32:
            raise ValueError()
    except Exception:
        raise RuntimeError("Production requires QUARANTINE_ENCRYPTION_KEY (base64-encoded 32-byte key).")



def validate_production_quarantine_storage(environ=None) -> bool:
    """Fail closed unless production quarantine has isolated, TLS-protected S3 targets."""
    env = os.environ if environ is None else environ
    backend = env.get("QUARANTINE_STORAGE_BACKEND", "filesystem").strip().lower()
    if backend != "s3":
        raise RuntimeError("Production requires QUARANTINE_STORAGE_BACKEND=s3; filesystem quarantine is not a durable backup target.")
    if env.get("QUARANTINE_S3_VERIFY_TLS", "true").strip().lower() not in {"1", "true", "yes"}:
        raise RuntimeError("Production S3 quarantine requires QUARANTINE_S3_VERIFY_TLS=true.")
    endpoint = env.get("QUARANTINE_S3_ENDPOINT_URL", "").strip()
    if endpoint and not endpoint.startswith("https://"):
        raise RuntimeError("Production QUARANTINE_S3_ENDPOINT_URL must use HTTPS.")
    for name in ("QUARANTINE_S3_BUCKET", "QUARANTINE_S3_ACCESS_KEY", "QUARANTINE_S3_SECRET_KEY"):
        if not env.get(name, "").strip():
            raise RuntimeError(f"Production requires {name}.")
    primary = env["QUARANTINE_S3_BUCKET"].strip()
    backup = env.get("QUARANTINE_S3_BACKUP_BUCKET", "").strip()
    restore = env.get("QUARANTINE_S3_RESTORE_TEST_BUCKET", "").strip()
    if not backup or not restore:
        raise RuntimeError("Production requires distinct QUARANTINE_S3_BACKUP_BUCKET and QUARANTINE_S3_RESTORE_TEST_BUCKET targets.")
    if len({primary, backup, restore}) != 3:
        raise RuntimeError("Primary, backup and isolated restore-test S3 buckets must all be different.")
    return True


if settings.environment == "production":
    validate_production_quarantine_storage()


def validate_production_database_backup(environ=None) -> bool:
    """Require KMS envelope encryption and an isolated TLS-protected backup destination."""
    import re

    env = os.environ if environ is None else environ
    bucket = env.get("DATABASE_BACKUP_S3_BUCKET", "").strip()
    if not bucket:
        raise RuntimeError("Production requires DATABASE_BACKUP_S3_BUCKET.")
    if bucket in {
        env.get("QUARANTINE_S3_BUCKET", "").strip(),
        env.get("QUARANTINE_S3_BACKUP_BUCKET", "").strip(),
        env.get("QUARANTINE_S3_RESTORE_TEST_BUCKET", "").strip(),
    }:
        raise RuntimeError("PostgreSQL backup bucket must be separate from all quarantine evidence buckets.")
    if env.get("DATABASE_BACKUP_S3_VERIFY_TLS", "true").strip().lower() not in {"1", "true", "yes"}:
        raise RuntimeError("Production database backups require DATABASE_BACKUP_S3_VERIFY_TLS=true.")
    endpoint = env.get("DATABASE_BACKUP_S3_ENDPOINT_URL", "").strip()
    if endpoint and not endpoint.startswith("https://"):
        raise RuntimeError("DATABASE_BACKUP_S3_ENDPOINT_URL must use HTTPS.")

    # Production backup code uses GenerateDataKey/Decrypt with a customer-managed
    # KMS key. Static AES keys are demo-only and must never be accepted as a
    # production fallback. A KMS endpoint override is reserved for isolated tests.
    kms_key_id = env.get("DATABASE_BACKUP_KMS_KEY_ID", "").strip()
    kms_region = env.get("DATABASE_BACKUP_KMS_REGION", "").strip()
    if not kms_key_id or any(character.isspace() for character in kms_key_id):
        raise RuntimeError("Production requires DATABASE_BACKUP_KMS_KEY_ID (customer-managed KMS key ARN or alias).")
    if not re.fullmatch(r"[a-z]{2}(?:-[a-z0-9]+)+-[0-9]+", kms_region):
        raise RuntimeError("Production requires a valid DATABASE_BACKUP_KMS_REGION.")
    if env.get("DATABASE_BACKUP_ENCRYPTION_KEY", "").strip():
        raise RuntimeError("DATABASE_BACKUP_ENCRYPTION_KEY is demo-only; production must use KMS envelope encryption.")
    if env.get("DATABASE_BACKUP_KMS_ENDPOINT_URL", "").strip():
        raise RuntimeError("DATABASE_BACKUP_KMS_ENDPOINT_URL overrides are forbidden in production.")

    try:
        interval = int(env.get("DATABASE_BACKUP_INTERVAL_SECONDS", "86400"))
    except ValueError as exc:
        raise RuntimeError("DATABASE_BACKUP_INTERVAL_SECONDS must be an integer of at least 300.") from exc
    if interval < 300:
        raise RuntimeError("DATABASE_BACKUP_INTERVAL_SECONDS must be at least 300.")
    return True


if settings.environment == "production":
    validate_production_database_backup()
