# Security model and limitations

## Implemented baseline
- PBKDF2-HMAC-SHA256 password hashing with random per-password salt.
- HMAC-signed one-hour bearer token.
- Role-based route dependencies.
- Tenant filter on documents and alerts.
- Structured audit event emission.
- Local model endpoint inside Compose network.

## Not production-complete
The custom token implementation is not a replacement for an audited OIDC provider. There is no MFA, rate limiting, refresh/revocation, password reset, account lockout, key vault, row-level security, WORM audit sink, TLS termination, CSRF protection, malware scanning or formal policy engine.

## Required controls before production
Threat model; secure SDLC; dependency/container scanning; SAST/DAST; penetration test; secrets manager; KMS/HSM; TLS; network segmentation; least privilege; durable immutable audit; backup restore drills; incident response; data classification; retention and deletion; model governance; jurisdiction-specific compliance assessment.
