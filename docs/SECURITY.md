# Security model and limitations

## Implemented baseline in the P0 branch

- PBKDF2-HMAC-SHA256 password hashing with random per-password salt.
- Short-lived HS256 access tokens with issuer/expiry validation.
- Opaque refresh tokens stored as SHA-256 hashes, rotated on refresh.
- Server-side sessions with expiry and revocation checks.
- TOTP MFA with AES-256-GCM encrypted secrets.
- Role-to-permission mapping and granular API permission dependencies.
- PostgreSQL RLS with FORCE RLS and transaction-local tenant context on tenant-owned tables.
- Separate non-superuser runtime role (`sovereign_app`) with NOBYPASSRLS; migrations use a separate admin connection.
- Hash-chained audit events with UPDATE/DELETE/TRUNCATE triggers.
- Approval workflow with maker-checker separation and append-only decisions.

## Important limitations

- Local IAM is not enterprise OIDC/SAML SSO.
- The `auth_lookup` flag is a deliberately narrow exception for pre-auth login and password-reset token lookup. Keep it private to those authentication code paths.
- Tenant control-plane provisioning, user administration UI, OIDC/SAML SSO, and session-management UI are not complete.
- Hash chaining inside the application database is not independent WORM retention, external SIEM storage or proof against a database superuser.
- MFA secrets support versioned AES-256-GCM key IDs (`MFA_ENCRYPTION_KEYS`, `MFA_ENCRYPTION_ACTIVE_KEY_ID`) with legacy v1 read compatibility. Run the rotation script in dry-run mode, then apply with all old keys retained; remove old keys only after a zero-legacy verification and a tested backup.
- Approval workflow records requests and decisions; it does not automatically execute or enforce the underlying business action.
- Every future tenant-owned table must add RLS policies and cross-tenant tests.

## Production requirements

Use a dedicated non-superuser runtime database role; never run the API with the migration owner or a BYPASSRLS role. Configure TLS, secrets manager/KMS, network segmentation, encrypted backups, restore drills, monitoring, incident response, retention, data classification and external audit retention. Complete threat modeling, SAST/DAST, independent penetration testing, legal/regulatory review and model-risk governance before connecting real financial data.


## MFA encryption key rotation

Configure `MFA_ENCRYPTION_KEYS` as a JSON object mapping stable key IDs to base64-encoded 32-byte keys, and set `MFA_ENCRYPTION_ACTIVE_KEY_ID` to the key used for new writes. Keep `MFA_ENCRYPTION_KEY` configured during migration because it decrypts legacy v1 ciphertexts. Store all values in a secrets manager; never commit actual keys.

From the backend container, first run:

```bash
python -m app.scripts.rotate_mfa_keys
```

Review the counts, then run the explicit write mode:

```bash
python -m app.scripts.rotate_mfa_keys --apply
```

The script re-encrypts existing MFA and pending MFA secrets per tenant and writes an audit event. Dry-run validates decryptability without changing the database and reports `legacy_v1_remaining_before_rotation`, `non_active_v2_remaining_before_rotation`, and counts grouped by `old_key_ids_remaining_before_rotation`. In apply mode, the counts describe the state before that run; run dry-run again afterward and require both remaining counts to be zero before retiring any old key. Keep every prior key configured until no ciphertext references it, and retain a tested database backup before retiring any key. This is an operator-run procedure; it does not automatically rotate secrets or remove old keys.


## Password recovery

The API exposes:

- `POST /api/v1/auth/password/forgot` — accepts an email address and always returns the same generic 202 response, whether or not the account exists.
- `POST /api/v1/auth/password/reset` — accepts a one-time token and a new password (12–200 characters).

Reset tokens are generated with a cryptographically secure random source; only SHA-256 token hashes are stored. Tokens expire after `PASSWORD_RESET_MINUTES` (5–60 minutes), and prior outstanding tokens are invalidated when a new request is issued. Successful redemption is transactionally single-use, updates the PBKDF2 password hash, revokes every active session, invalidates remaining reset tokens and writes an audit event. Tenant-owned token rows use FORCE RLS. Pre-auth token resolution uses the narrowly scoped `auth_lookup` DB setting and sets tenant context before any write.

Requests are throttled in shared PostgreSQL state: 3 requests per email/IP key per hour and 10 completion attempts per source IP per hour. Only HMAC digests of normalized email/IP keys are stored. The application uses the ASGI client address; deployments behind proxies must configure trusted proxy handling at the edge and must not trust arbitrary client-supplied forwarding headers.

Configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `PASSWORD_RESET_URL` and optional paired `SMTP_USERNAME`/`SMTP_PASSWORD` using deployment secrets. SMTP uses STARTTLS by default; set `SMTP_USE_SSL=true` for implicit TLS. Production startup requires an HTTPS reset URL and SMTP host/from address. Never put credentials in source control. Password-reset messages are durably queued in the encrypted PostgreSQL outbox and delivered by the dedicated worker; see the Durable password-reset email outbox section below.

The API does not reveal whether an email exists. A reset link is sent only for an active account and only when mail delivery is configured. The Nuxt console includes the reset form and reads the token from the configured frontend URL query string; no password-reset token is returned by the API. The app sets `Referrer-Policy: no-referrer`. Keep third-party analytics and assets off the reset screen, and serve the frontend from a trusted HTTPS origin.

This flow does not replace breached-password screening, phishing-resistant MFA, independent security review, or production SMTP deliverability monitoring.


## Durable password-reset email outbox

Password-reset messages are written to the PostgreSQL `email_outbox` table in the same tenant-scoped transaction as the one-time reset token and audit event. The outbox stores only AES-256-GCM ciphertext for the recipient and reset URL; the dedicated `EMAIL_OUTBOX_ENCRYPTION_KEY` must be a base64-encoded 32-byte key and must not be reused for MFA or quarantine encryption. The table uses FORCE RLS and contains delivery state, retry metadata and expiry, not plaintext email addresses or bearer tokens.

The `email-worker` Compose service claims work using `FOR UPDATE SKIP LOCKED`, retries transient SMTP failures with bounded exponential backoff (up to 8 attempts), reclaims stale worker leases, and stops delivery once the reset link expires. On sent, terminal-failed or expired messages, ciphertext is cleared. Error records store exception class names only; worker logs do not include recipient addresses, message bodies, tokens, or exception text.

Delivery is **at-least-once**, not exactly-once: a worker crash after SMTP accepts a message but before the database marks it sent can result in a duplicate email. The reset token remains single-use. Monitor queued/failed counts and SMTP delivery externally; no email provider delivery guarantee is implied.

Generate a dedicated key with `python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"`. Set `EMAIL_OUTBOX_ENCRYPTION_KEY` in `.env` / `.env.production` through a secrets manager, and set `EMAIL_OUTBOX_POLL_SECONDS` as desired. Alembic migration `0010_email_outbox` creates the table. Compose starts the worker independently from the API. Back up the key securely: losing it makes queued message payloads undecryptable; rotating it requires a planned versioned-key migration before removing the old key.
