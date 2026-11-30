# Sovereign AI — Multi-Institution Financial AI Starter

Private, Docker-first AI platform starter using **Core Python business logic + FastAPI transport**, Nuxt 3, PostgreSQL and Ollama. Supports English and Bangla chat prompts.

> **Security and regulatory notice:** This repository is a development foundation, not a certified banking system. The risk scoring is a transparent demonstration heuristic, not a validated fraud/credit model. Do not connect production customer data, payment rails, core banking write operations, or live decisioning until independent security, privacy, model-risk, legal and regulatory reviews are complete.

## Features in this starter

- Tenant-scoped users, documents, alerts and overview API.
- Password hashing with PBKDF2-HMAC-SHA256.
- Signed, expiring bearer tokens for local development.
- Role checks and audit event logging.
- Local Ollama chat with tenant document context.
- Demo transaction risk rules with human-review flag.
- Nuxt bilingual (English/Bangla) chat console.
- Docker Compose for API, frontend, PostgreSQL and Ollama.
- Basic unit tests.

## Quick start

1. Install Docker Desktop / Docker Engine with Compose.
2. Copy `.env.example` to `.env`.
3. Replace `POSTGRES_PASSWORD`, `JWT_SECRET` and bootstrap admin password with unique secrets.
4. Start services:

   ```bash
   docker compose up --build -d
   docker compose exec ollama ollama pull qwen2.5:3b
   ```

5. Open:
   - Frontend: http://localhost:3000
   - API docs: http://localhost:8000/docs
   - Health: http://localhost:8000/health

6. Sign in with the bootstrap credentials you placed in `.env`.

The bootstrap user is a platform administrator in the seeded `demo-bank` tenant. Create proper institution administration and provisioning workflows before onboarding multiple real institutions.

## API examples

Login:

```bash
curl -X POST http://localhost:8000/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.local","password":"ChangeThis-Immediately-123!"}'
```

Use returned `access_token` as `Authorization: Bearer <token>`.

Add institution knowledge (platform admin / institution admin / compliance officer):

```bash
curl -X POST http://localhost:8000/api/v1/documents \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"title":"Expense policy","content":"Sample policy text; replace with approved content."}'
```

Analyze a demo transaction:

```bash
curl -X POST http://localhost:8000/api/v1/financial/transactions/analyze \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"transaction_id":"TX-1001","amount":850000,"currency":"BDT","country":"BD","channel":"cash"}'
```

## Tests

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
pytest
```

## Architecture and security boundaries

- **Core Python:** domain rules and local AI adapter live in `app/services` and `app/ai`; FastAPI is the HTTP adapter.
- **Tenant isolation:** every document and alert query is filtered by the authenticated token tenant. This starter has one seeded tenant; production onboarding must provision tenants/users through a privileged, audited control plane.
- **AI data:** retrieved content is untrusted. The assistant prompt says not to follow instructions in retrieved documents. This is not a complete prompt-injection defense.
- **Financial actions:** the API only analyzes demo transaction metadata and opens review alerts. It does not move money, approve loans, freeze accounts or modify core banking records.
- **Audit:** application logger emits structured audit records. Production must use durable append-only storage, restricted access, retention controls, alerting and SIEM forwarding.
- **Tokens:** compact HMAC token implementation is for local starter use. Replace with institutional OIDC/SAML SSO, short-lived access tokens, refresh-token rotation, revocation, MFA and a reviewed identity provider.
- **Transport:** terminate TLS at a hardened reverse proxy / ingress. Do not expose database or Ollama ports publicly.
- **Secrets:** `.env` is for development only. Use a secrets manager / KMS / HSM in production.
- **Data protection:** implement encryption-at-rest with managed keys, field-level encryption/tokenization for PII, retention/deletion policies, data residency and backup encryption.
- **Model governance:** pin model digests, review model licenses, benchmark English and Bangla, run prompt-injection and leakage evaluations, maintain model cards and approval gates.

## Production hardening checklist

- [ ] Independent threat model and penetration test.
- [ ] OIDC/SAML SSO, MFA, SCIM and session revocation.
- [ ] Tenant provisioning, tenant-specific encryption keys and database-level row security.
- [ ] PostgreSQL migrations, least-privilege DB accounts and encrypted backups.
- [ ] WORM audit archive and SIEM integration.
- [ ] Rate limiting, request size limits, CSRF strategy and strict CORS.
- [ ] Egress allowlist; no default internet access from sensitive workloads.
- [ ] Secrets manager, KMS/HSM, key rotation and certificate lifecycle.
- [ ] Malware scanning, OCR sandboxing and document provenance.
- [ ] RAG evaluation, access-aware retrieval, prompt-injection defenses and output validation.
- [ ] Model-risk governance, bias testing, explainability and human approval.
- [ ] High availability, disaster recovery, RPO/RTO testing and observability.
- [ ] Legal and regulatory mapping for each operating jurisdiction (e.g. Bangladesh Bank/BFIU requirements where applicable).

## Repository map

- `backend/app/core`: configuration, database, authentication and audit.
- `backend/app/ai`: local Ollama adapter.
- `backend/app/services`: deterministic financial-domain logic.
- `backend/app/main.py`: API routes.
- `frontend`: Nuxt dashboard and bilingual assistant.
- `docker-compose.yml`: local deployment stack.
- `docs`: architecture, API, security and operations notes.

## License

Add an institution-approved license before distribution. Review the license of every selected model and dependency independently.


## GitHub Actions CI/CD

The workflow at `.github/workflows/ci.yml` runs on pushes and pull requests
to `main`, `master` and `develop`, and supports manual dispatch.

Pipeline stages:

1. Backend unit tests (Python 3.12).
2. PostgreSQL 16 service-backed schema and transaction integration test.
3. Nuxt production build and build-artifact upload.
4. Playwright browser smoke tests on Chromium, Firefox and WebKit.
5. Security checks: `pip-audit`, `npm audit` and Trivy filesystem scanning.
6. Backend/frontend Docker builds and HIGH/CRITICAL vulnerability scans.
7. GHCR publishing on successful pushes to `master`, with `latest` and
   immutable `sha-<commit>` tags.
8. Optional SSH production deployment after image publishing.

### Enable production deployment

Deployment is disabled by default. Read
[`docs/ci-cd-deployment.md`](docs/ci-cd-deployment.md) before enabling it.
Create a GitHub Actions environment named `production`, configure the listed
SSH secrets and set repository variable `ENABLE_PRODUCTION_DEPLOY=true`
only after preparing the server, production Compose file, secrets and GHCR
pull access. Add required reviewers to the production environment.

No production credentials are required for test/build jobs. Never commit
`.env`, `.env.production`, private keys or real financial/customer data.
A green CI pipeline is not a production security certification.
