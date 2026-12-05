# Enterprise OIDC SSO

This increment implements tenant-specific OpenID Connect Authorization Code flow with PKCE S256. SAML is intentionally a separate future increment.

## Security controls
- Tenant-scoped provider configuration and FORCE RLS on provider and login-transaction tables.
- HTTPS-only discovery, public-IP resolution checks, same-origin authorization/token/JWKS endpoints, and redirects disabled.
- Authorization Code + PKCE, random state, nonce, five-minute expiry and atomic one-time state consumption.
- ID token signature verification using issuer JWKS; only RS256/ES256; issuer, audience, expiry, issued-at, nonce, verified email and subject checks.
- Existing active account mapping by verified email within the same tenant only; no JIT provisioning.
- Local TOTP or one-time recovery code is mandatory before a normal application session is created.
- Client secret and PKCE verifier encrypted with AES-256-GCM and tenant/purpose AAD using a dedicated key.
- Audit events for provider changes, disablement and login lifecycle.

## Environment
Generate a dedicated 32-byte key:
```bash
python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
```
Set OIDC_ENCRYPTION_KEY and OIDC_CALLBACK_URL in the API environment. Never reuse MFA, quarantine or email-outbox keys. Production callback must be HTTPS and exactly registered at the IdP.

## API sequence
1. Admin: PUT /api/v1/auth/sso/oidc/{tenant_id}/provider with issuer, client_id, client_secret and enabled.
2. Browser: GET /api/v1/auth/sso/oidc/{tenant_id}/start.
3. IdP redirects to GET /api/v1/auth/sso/oidc/callback?code=...&state=... .
4. Complete local MFA using POST /api/v1/auth/sso/oidc/mfa/complete with mfa_challenge and OTP or recovery_code.
5. Provider status: GET /api/v1/auth/sso/oidc/{tenant_id}/provider; disable: POST /api/v1/auth/sso/oidc/{tenant_id}/disable.

## Limitations
No SAML, JIT provisioning, IdP-initiated flow, group/role mapping or automatic MFA enrollment. Users must be provisioned and have local TOTP MFA enabled. The API callback returns JSON for the frontend to consume; never place bearer tokens in URLs or logs. Public-IP checks reduce SSRF exposure; production egress controls and DNS-pinning defenses remain recommended. Apply migration only through reviewed deployment.


## MFA replay hardening (migration 0012)
- Every OIDC MFA challenge is stored by hash, tenant/user-bound, expires after five minutes, and can be consumed once.
- Each challenge permits at most five failed attempts; the fifth failure locks the challenge.
- TOTP acceptance atomically advances users.mfa_last_totp_counter, preventing reuse of a valid time-step code in a later SSO challenge.
- Recovery codes remain single-use through atomic delete/returning.
- The application now requires a production OIDC_ALLOWED_HOSTS exact hostname allowlist whenever OIDC is configured. This reduces SSRF surface but is not a substitute for network egress filtering and DNS-pinning protections at the infrastructure layer.
