# Sovereign AI — Multi-Institution Financial AI Platform

Docker-first bilingual (English/Bangla) financial AI platform foundation built with FastAPI, Nuxt, PostgreSQL/pgvector and Ollama.

> **Release scope and safety:** v1.0.0 is a software platform foundation, not a certified banking system. Risk and fraud indicators are advisory prototypes, not validated credit/fraud models. Do not connect production customer data, payment rails, core-banking write operations or automated financial decisioning until independent security, privacy, model-risk, legal and regulatory reviews are complete.

## Platform foundation

- Multi-tenant API with PostgreSQL Alembic migrations, FORCE RLS and transaction-local tenant context.
- Separate least-privilege runtime database role and migration credentials.
- Password authentication, rotating/revocable sessions, MFA, recovery codes, throttling and password reset.
- Granular permission catalog, maker-checker approval records and tamper-evident hash-chained audit events.
- OIDC and SP-initiated SAML SSO foundations with tenant-bound configuration and local MFA enforcement.
- Ollama model integration, tenant/ACL-filtered private RAG, document extraction/OCR, embeddings and asynchronous workers.
- Encrypted quarantine storage, retention/legal-hold controls, encrypted email outbox and operational scripts.
- Docker Compose, CI/CD, backend unit/integration tests, Nuxt production build, browser smoke tests and image vulnerability scanning.

## One-command fictional institution demo

For a fully synthetic showcase using Docker Desktop, run **`./demo.ps1`** in Windows PowerShell
or **`sh ./demo.sh`** on macOS/Linux. The launcher creates local random secrets, starts the
Compose stack, downloads the local Ollama model and seeds the fictional Sovereign Demo Bank.
Demo credentials, reset steps and workflow details are in [docs/DEMO.md](docs/DEMO.md).
This demo is isolated from real banks, customers, payment rails and sanctions subjects.

## Quick start — source build

1. Install Docker Engine/Desktop and Docker Compose.
2. Copy `.env.example` to `.env`.
3. Replace every sample password and encryption key with unique random values. Generate 32-byte base64 keys with:

   ```bash
   python -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
   ```

4. Start the development stack:

   ```bash
   docker compose up --build -d
   docker compose exec ollama ollama pull qwen2.5:3b
   ```

5. Open the frontend at http://localhost:3000, API docs at http://localhost:8000/docs and API health at http://localhost:8000/health.

Use URL-safe characters for `POSTGRES_APP_PASSWORD` (letters, digits, hyphen and underscore), because it is embedded in the Compose connection URL. Never use sample values in production.

## Run published Docker images

The release compose configuration can pull the published API and web images instead of building them locally. Set `SOVEREIGN_AI_VERSION` to a published immutable tag, then:

```bash
docker compose pull
docker compose up -d --no-build
```

See [Docker image publishing and release operations](docs/RELEASE.md). Workers reuse the API image. Do not use `latest` for controlled deployments; pin an immutable release or commit tag.

## Core APIs

- Authentication: `/api/v1/auth/*` (login, refresh, logout, MFA, password recovery, OIDC/SAML flows).
- Approvals: `/api/v1/approvals` and `/api/v1/approvals/{id}/decision`.
- Audit: `/api/v1/audit/events`.
- AI: `/api/v1/ai/*`.
- Documents and knowledge: `/api/v1/documents/*`, `/api/v1/knowledge/*`.

API route availability and required permissions are defined by the running application and its OpenAPI schema at `/docs`.

## Database migrations and tests

The API entrypoint provisions the runtime database role, applies Alembic migrations using `MIGRATION_DATABASE_URL`, and starts the API using the non-superuser `DATABASE_URL`.

```bash
cd backend
python -m app.bootstrap_db_role
alembic upgrade head
pytest -q
```

## Security boundaries and release limitations

- This is a platform foundation/starter release, not a production banking certification or regulatory approval.
- OIDC/SAML deployments require institution-specific IdP configuration, certificate/key management, callback/ACS validation and independent security review. SAML currently supports SP-initiated flow; IdP-initiated SSO and Single Logout are not implemented, and AuthnRequests are not signed.
- Audit hash chaining is tamper-evident within the database; it is not independent WORM storage or proof against a database superuser.
- Approval records enforce maker-checker separation but do not automatically execute or guarantee enforcement of every downstream business action.
- Fraud/risk indicators are heuristic and must remain human-reviewed; they must not autonomously approve, reject, freeze or block financial activity.
- Production operators must provide TLS, network segmentation, secrets manager/KMS, external audit retention, monitoring/alerting, incident response, encrypted backups and tested disaster recovery.
- Complete independent penetration testing, threat modelling, privacy/legal/regulatory assessment and model-risk validation before using real financial/customer data.

See [architecture](docs/ARCHITECTURE.md), [security](docs/SECURITY.md), [operations](docs/OPERATIONS.md), [P0 implementation notes](docs/P0_IMPLEMENTATION.md) and [release checklist](docs/RELEASE.md).

A green CI run verifies the tested code paths; it is not a production security certification. Never commit `.env`, private keys, credentials or real customer/financial data.
