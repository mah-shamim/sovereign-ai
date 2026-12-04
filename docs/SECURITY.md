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
- The `auth_lookup` flag is a deliberately narrow exception for credential lookup. Keep it private to the login code path.
- Tenant control-plane provisioning, user administration UI, account lockout, password reset, recovery codes, rate limiting and session-management UI are not complete.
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

The script re-encrypts existing MFA and pending MFA secrets per tenant and writes an audit event. Re-run dry-run until `legacy_remaining` is zero. Keep prior key IDs available until no ciphertext references them, and retain a tested database backup before retiring any key. This is an operator-run procedure; it does not automatically rotate secrets or remove old keys.
