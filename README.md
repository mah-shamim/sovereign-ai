# Sovereign AI — Multi-Institution Financial AI Platform Starter

Private, Docker-first AI platform using FastAPI, Nuxt 3, PostgreSQL and Ollama. Supports English and Bangla assistant prompts.

> **Security and regulatory notice:** This repository is a development foundation, not a certified banking system. The transaction risk score is a demonstration heuristic, not a validated fraud or credit model. Do not connect production customer data, payment rails, core banking write operations or live decisioning until independent security, privacy, model-risk, legal and regulatory reviews are complete.

## Current foundation

- FastAPI API and Nuxt frontend.
- PostgreSQL schema managed by Alembic.
- Tenant context propagated transaction-locally to PostgreSQL.
- PostgreSQL Row-Level Security (RLS) with FORCE RLS on tenant-owned identity, document, alert, session, approval and audit tables.
- Dedicated non-superuser `sovereign_app` runtime database role; schema migrations use a separate admin connection.
- Local IAM: PBKDF2 password hashing, short-lived signed access tokens, rotating opaque refresh tokens, server-side session revocation.
- TOTP MFA with AES-256-GCM encrypted MFA secrets.
- Permission catalog and role-to-permission authorization.
- Hash-chained audit events protected against UPDATE, DELETE and TRUNCATE.
- Approval request/decision workflow with maker-checker enforcement.
- Local Ollama chat with tenant document context.
- Demo transaction risk rules with human-review flag.
- Docker Compose, GitHub Actions, unit and PostgreSQL integration tests.

## Quick start

1. Install Docker Desktop / Docker Engine with Compose.
2. Copy `.env.example` to `.env`.
3. Set unique values for `POSTGRES_PASSWORD`, `POSTGRES_APP_PASSWORD`, `JWT_SECRET`, `MFA_ENCRYPTION_KEY` and `BOOTSTRAP_ADMIN_PASSWORD`.
4. Generate an MFA key:

   ```bash
   python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
   ```

5. Start services:

   ```bash
   docker compose up --build -d
   docker compose exec ollama ollama pull qwen2.5:3b
   ```

6. Open:
   - Frontend: http://localhost:3000
   - API docs: http://localhost:8000/docs
   - Health: http://localhost:8000/health

7. Sign in using the bootstrap credentials from `.env`. The bootstrap user is a platform administrator in the seeded `demo-bank` tenant.

Use URL-safe characters for `POSTGRES_APP_PASSWORD` (letters, digits, hyphen and underscore) because it is embedded in the Compose connection URL. Do not use sample values in production.

## Authentication API

- `POST /api/v1/auth/login` — returns access and refresh tokens.
- `POST /api/v1/auth/refresh` — rotates the refresh token and issues a new access token.
- `POST /api/v1/auth/logout` — revokes the current server-side session.
- `POST /api/v1/auth/mfa/enroll` — starts TOTP enrollment.
- `POST /api/v1/auth/mfa/confirm` — confirms TOTP enrollment.
- `GET /api/v1/me` — returns the authenticated identity and granted permissions.

When MFA is enabled, include the six-digit `otp` field in login requests.

## Approval and audit API

- `POST /api/v1/approvals` — create an approval request.
- `GET /api/v1/approvals` — list tenant-scoped requests.
- `POST /api/v1/approvals/{id}/decision` — approve/reject; the requester cannot decide their own request.
- `GET /api/v1/audit/events` — read tenant-scoped audit events (requires `audit.read`).

Approval is a workflow record only. Business modules must explicitly verify an approval before executing the protected action.

## Migrations and tests

The API container provisions the runtime DB role, applies Alembic migrations through `MIGRATION_DATABASE_URL`, then runs Uvicorn through the non-superuser `DATABASE_URL`.

Manual:

```bash
cd backend
python -m app.bootstrap_db_role
alembic upgrade head
pytest -q
```

## Security boundaries and remaining work

- Built-in IAM is local authentication, not enterprise OIDC/SAML SSO.
- PostgreSQL superusers and BYPASSRLS roles bypass RLS; production runtime must use the generated `sovereign_app` role, never the migration/admin account.
- The login-only `auth_lookup` database context is narrowly used for credential lookup; all other user-table access is tenant-scoped.
- Audit hash chains are tamper-evident within the database, not external WORM storage or independent verification.
- MFA key rotation, recovery codes, account lockout, password reset, rate limiting and session-management UI remain required.
- Configure TLS termination, network segmentation, KMS/secrets management, encrypted backups, monitoring and disaster recovery.
- Add tenant-scoped RLS and cross-tenant tests for every new tenant-owned table.
- Add enterprise SSO, external WORM/SIEM audit retention, policy-driven multi-approver workflows and independent security assessment.
- The transaction risk scorer remains a prototype heuristic, not validated fraud detection.

Read [P0 implementation notes](docs/P0_IMPLEMENTATION.md), [architecture](docs/ARCHITECTURE.md), [security notes](docs/SECURITY.md) and [operations](docs/OPERATIONS.md).

A passing CI workflow is not a production security certification. Do not process real financial data until institutional security, legal and model-risk acceptance is complete.

## GitHub Actions CI/CD

The workflow runs backend unit tests, PostgreSQL migration/RLS tests, Nuxt build, Playwright Chromium/Firefox/WebKit tests, dependency and Trivy scans, Docker image scans and GHCR publishing. Production deployment remains opt-in and disabled unless repository variable `ENABLE_PRODUCTION_DEPLOY=true` is explicitly configured.

Never commit `.env`, `.env.production`, private keys or real financial/customer data.
