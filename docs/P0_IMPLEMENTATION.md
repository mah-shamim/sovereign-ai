# P0 Security & Platform Foundation

## Implemented in this branch

- Alembic schema migration and migration-on-container-start.
- Transaction-local PostgreSQL tenant context and RLS with FORCE RLS for users, documents, financial alerts, sessions, user-role assignments, approval requests/decisions and audit events.
- A dedicated `sovereign_app` runtime DB role provisioned with `NOSUPERUSER`, `NOBYPASSRLS`, no create-role/database privileges and only DML grants. Schema migrations use a separate admin connection.
- Local IAM with PBKDF2 password verification, short-lived signed access tokens, hashed opaque rotating refresh tokens, persisted sessions, expiry and revocation.
- Optional TOTP MFA with AES-256-GCM encrypted secrets.
- Permission catalog and role-to-permission mapping enforced by FastAPI dependencies.
- Hash-chained audit events with UPDATE/DELETE/TRUNCATE protection.
- Approval request and decision records with maker-checker enforcement and append-only decisions.

## Configuration

Copy `.env.example` to `.env` and set unique secrets. Generate an app DB password using URL-safe characters (for example Python `secrets.token_urlsafe(32)`). Generate the MFA key:

```bash
python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
```

Set `POSTGRES_APP_PASSWORD`, `JWT_SECRET`, `MFA_ENCRYPTION_KEY`, `POSTGRES_PASSWORD` and `BOOTSTRAP_ADMIN_PASSWORD` before starting. Do not use example values in production.

## Institution bootstrap

Development defaults use `demo-bank` and `admin@example.local` only for local/demo environments. Production startup now requires explicit `BOOTSTRAP_TENANT_ID` (not `demo-bank`), `BOOTSTRAP_TENANT_NAME` (not the demo label), and a real `BOOTSTRAP_ADMIN_EMAIL`. The bootstrap user and role assignment are created under that configured tenant. Set these values through the deployment secret/configuration manager; do not commit institution identifiers or credentials.

## Migration and startup

The container provisions/updates the least-privilege runtime DB role, runs `alembic upgrade head` using `MIGRATION_DATABASE_URL`, then starts Uvicorn using `DATABASE_URL` (the non-superuser app role).

Manual migration:

```bash
cd backend
python -m app.bootstrap_db_role
alembic upgrade head
pytest -q
```

Back up existing databases before migration. Existing starter tables are preserved and extended idempotently by `0001_p0_foundation`.

## Tenant isolation

Every tenant-scoped unit of work must call `db_session(tenant_id)`. It sets `app.tenant_id` using parameterized `set_config(..., true)`, which is transaction-local and cleared on commit/rollback. Missing context defaults to deny under RLS.

The login credential lookup is the only path using `db_session(auth_lookup=True)`; it temporarily enables the narrowly scoped users-table login policy. Keep this flag private to authentication code. Runtime DB credentials must never be superuser or BYPASSRLS. PostgreSQL superusers bypass RLS regardless of policies.

## IAM and MFA

The built-in implementation is local IAM, not enterprise OIDC/SSO. Access tokens expire quickly; refresh tokens are random opaque values stored as SHA-256 hashes and rotated on use. Logout revokes the server-side session. MFA endpoints:

- `POST /api/v1/auth/mfa/enroll`
- `POST /api/v1/auth/mfa/confirm`

Login accepts a six-digit `otp` when MFA is enabled. The enrollment response displays the secret once. Protect the MFA key separately from the database and JWT key.

## Permissions

The migration seeds a starter permission catalog and mappings for platform admin, institution admin, risk analyst, fraud analyst, compliance officer and employee. Extend the catalog and role grants through reviewed migrations. Do not grant wildcard permissions to institution-level administrators.

## Audit and approvals

Audit records are hash chained per tenant and database triggers reject row updates, deletes and truncation. This is tamper-evident application storage, not external WORM retention or independent audit verification.

Approval endpoints:

- `POST /api/v1/approvals`
- `GET /api/v1/approvals`
- `POST /api/v1/approvals/{id}/decision`

A requester cannot decide their own request. Decisions are append-only. Approval records do not execute the underlying business action; each module must verify approval before executing a protected operation.

## Remaining P0/P1 release gates

- Configure enterprise OIDC/SSO if required, password recovery, rate limiting, lockout, recovery codes and session-management UI.
- Add independent audit-chain verification and external WORM/SIEM export.
- Add tenant-scoped RLS to every new tenant-owned table and cross-tenant tests to every module.
- Add approval policy configuration, multiple approvers and expiry/delegation as required by institution policy.
- Review MFA key rotation/re-encryption procedures.
- Configure TLS, network segmentation, backup/restore and secrets rotation.
- Do not process real financial data until independent security review and institutional acceptance are complete.
