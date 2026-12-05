# Enterprise SAML 2.0 SSO

This increment adds SP-initiated SAML 2.0 SSO for tenant-configured identity providers. OIDC remains independently supported.

## Security controls
- IdP metadata is supplied by an authenticated institution/platform administrator and encrypted at rest using AES-256-GCM with tenant-bound AAD and a dedicated SAML key.
- Metadata is size-bounded; DTD/entity declarations are rejected; the IdP SSO endpoint must use HTTPS on port 443 and include a signing certificate.
- SP-initiated AuthnRequest only. RelayState is random, tenant-bound, stored as a hash, expires after five minutes and is consumed once.
- The OneLogin python3-saml toolkit runs in strict mode, validates signed assertions, destination/audience/issuer/time conditions, and correlates InResponseTo with the stored request ID. Unsolicited responses are rejected.
- Assertion IDs are SHA-256 hashed into a tenant-RLS replay ledger with a uniqueness constraint.
- A SAML identity must map to an active, pre-provisioned user in the same tenant. No JIT provisioning or automatic role mapping.
- Local MFA is mandatory. ACS returns a short-lived, one-time challenge for the existing TOTP/recovery-code endpoint; it does not issue an application session directly.
- Provider configuration, disablement, login initiation, assertion rejection and identity verification are audited.

## Configuration
Set a dedicated base64-encoded 32-byte `SAML_ENCRYPTION_KEY`, `SAML_SP_ENTITY_ID`, and HTTPS `SAML_ACS_URL`. Optionally set `SAML_SLO_URL`. Never reuse OIDC, MFA, quarantine or email-outbox keys. Verify the IdP signing-certificate fingerprint out-of-band before uploading metadata. For certificate rollover, upload refreshed metadata while the IdP retains overlap.

Generate a key:
```bash
python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

## API flow
1. Configure: `PUT /api/v1/auth/sso/saml/{tenant_id}/provider` with IdP metadata XML and optional email attribute.
2. Download SP metadata: `GET /api/v1/auth/sso/saml/{tenant_id}/metadata`.
3. Start login: `GET /api/v1/auth/sso/saml/{tenant_id}/start`; redirect the browser to the returned URL.
4. IdP posts SAMLResponse and RelayState to `POST /api/v1/auth/sso/saml/acs`.
5. Complete local MFA at `POST /api/v1/auth/sso/oidc/mfa/complete` with the returned challenge.
6. Disable: `POST /api/v1/auth/sso/saml/{tenant_id}/disable`.

## Limitations
- SP-initiated SSO only; IdP-initiated responses are rejected.
- AuthnRequests are not signed because no SP signing private key is configured. IdP-signed assertions are required. If an IdP requires signed AuthnRequests, add a dedicated SP keypair and reviewed key rotation before enabling that policy.
- Single Logout is not implemented; the SLO URL is metadata-only.
- Admin-supplied metadata must be checked against the IdP's published signing-certificate fingerprint out-of-band.
- This integration is not a production security certification. Complete IdP-specific interoperability, penetration testing, key rollover and operational review before production use.
