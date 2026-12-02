# Sovereign AI — Implementation Gap Analysis

**Repository:** `mah-shamim/sovereign-ai`  
**Branch reviewed:** `master`  
**Reviewed commit:** `b6ecc92234915f0751d3ea305803eb40649e8d1f`  
**Review type:** Source-tree and configuration review  
**Status:** Development starter; not production-ready

> This is a static review of the repository contents at the commit above. CI results show that the current starter builds and its existing tests pass; they do not demonstrate that the 11 target modules are implemented or that the platform is secure for production financial data.

## 1. Executive summary

The repository has a useful technical foundation: FastAPI, Nuxt, PostgreSQL, an Ollama adapter, basic password hashing, a custom development bearer token, tenant-filtered document/alert queries, a small heuristic transaction score, Docker Compose, documentation and GitHub Actions.

It does **not** yet implement the approved 11-module architecture. The backend currently has a small set of routes in `backend/app/main.py`, a minimal schema created with SQL statements in `backend/app/core/db.py`, and a single Nuxt screen in `frontend/app.vue`. There are no module-specific routers, domain models, migrations or dedicated frontend module pages for most of the target capabilities.

### Overall assessment

| Area | Current state | Assessment |
|---|---|---|
| Application foundation | FastAPI + Nuxt + PostgreSQL + Docker | Partial foundation exists |
| AI runtime | Basic Ollama chat adapter | Prototype |
| Multi-tenancy | Tenant field and query filters | Incomplete; no PostgreSQL RLS |
| Identity and access | PBKDF2, custom HMAC token, simple role check | Development-only |
| Financial intelligence | Demo transaction scoring and alert list | Prototype |
| Documents / RAG | Plain-text document storage and latest-five context | Basic prototype; not RAG |
| 11 core modules | Most have no dedicated implementation | Major gap |
| Frontend | Single login/chat screen | Major gap |
| Database lifecycle | Startup CREATE TABLE statements | No migration system |
| CI/CD | Unit, PostgreSQL, browser, security and image checks | Good starter pipeline |
| Production operations | Compose and opt-in SSH deployment | Incomplete operational controls |

## 2. Module-by-module gap analysis

Status definitions:
- **Partial:** Some related code exists, but important required capabilities are missing.
- **Prototype:** Demonstration logic exists; it must not be treated as validated financial functionality.
- **Missing:** No meaningful module implementation found in the reviewed source tree.

| # | Core module | Repository evidence | Status | Main gaps |
|---:|---|---|---|---|
| 1 | Sovereign AI Core | `backend/app/ai/engine.py` calls Ollama; model is configured through environment settings | Partial | No provider registry, model CRUD, routing, deployments, prompt versioning, agent orchestration, evaluation, quotas or model governance |
| 2 | Financial AI Assistant | `POST /api/v1/ai/chat` and one Nuxt chat screen | Partial | No conversation persistence, source-level citations, feedback, escalation, department ACL or conversation management |
| 3 | Banking Intelligence | Transaction request schema and analysis endpoint | Prototype | No accounts, transaction ledger ingestion, reconciliations, aggregates, dashboards, scheduled reports or banking connectors |
| 4 | Fraud Detection AI | `score_transaction()`, `financial_alerts` and alert status endpoint | Prototype | Heuristic only; no validated fraud model, velocity features, cases/evidence, investigation workflow, feedback loop or model monitoring |
| 5 | Risk Assessment AI | `backend/app/services/risk.py` provides simple transaction thresholds | Prototype | No credit/operational risk domain model, assessment history, factor attribution, scenario analysis, independent review or validated scoring |
| 6 | Compliance AI | `compliance_officer` is allowed to add plain-text documents | Missing | No AML/KYC profiles, screening, monitoring cases, policy controls, regulatory workflows or report approval |
| 7 | Document Intelligence | `ai_documents` table and `POST /api/v1/documents` accept title/content | Partial | No file upload, object storage, OCR, PDF parsing, malware scanning, classification, page extraction, document versions or extraction jobs |
| 8 | Knowledge Management | Chat reads up to five tenant documents and adds them to the prompt | Partial | No chunking, embeddings, pgvector, hybrid search, ACL-aware retrieval, knowledge bases, re-indexing or retrieval evaluation |
| 9 | Customer Support AI | No support-specific routes, models or UI found | Missing | No customer identity boundary, channels, tickets, handoff, support analytics or customer-safe knowledge policy |
| 10 | AI Administration | Bootstrap admin, role string and basic overview endpoint | Partial | No institution provisioning, department/user/role CRUD, granular permissions, model policy, quotas, API key lifecycle or tenant settings |
| 11 | Audit & Governance | `backend/app/core/audit.py` emits structured application log messages | Partial | No durable append-only audit store, WORM/SIEM integration, approval workflow, governance policy registry, audit search/export or tamper-evidence |

## 3. Shared platform capability gaps

| Capability | What exists | Required work | Priority |
|---|---|---|---|
| Multi-tenancy | `tenant_id` in starter tables and tenant filters in selected queries | Tenant control plane, tenant-aware repository layer, PostgreSQL RLS, transaction-scoped tenant context, cross-tenant tests | P0 |
| IAM / Authentication | PBKDF2 password hashing and custom HMAC bearer token | OIDC/OAuth2 integration, MFA, refresh rotation, revocation, session management, lockout, password recovery | P0 |
| Authorization | Role string and route-level `require_roles` | Permission catalog, role-permission mapping, resource/department ACL, separation of duties | P0 |
| Database migrations | Tables created at application startup | Alembic migrations, migration CI, schema constraints, indexes, downgrade/restore procedure | P0 |
| Audit | Structured log emission | Database/event pipeline, append-only storage, immutable archive, retention, SIEM export | P0 |
| Data protection | Environment-based secrets and tenant query filters | KMS/secrets manager, TLS, encryption at rest, field encryption/tokenization, masking, retention | P0 |
| Workflow / approvals | Alert status can be updated | Generic workflow state machine, approval requests/decisions, maker-checker, delegated approval | P1 |
| API gateway | FastAPI routes and CORS middleware | Reverse proxy/ingress, rate limits, request limits, WAF policy, API keys/scopes where needed | P1 |
| Integration gateway | No connector framework found | Adapter contracts, ingestion jobs, idempotency, reconciliation, retry/dead-letter handling | P1 |
| Background workers | No worker/queue service in Compose | Redis/queue, worker processes, retries, job status and scheduling | P1 |
| Object storage | No object storage service | Private S3-compatible storage, encryption, malware scanning and signed access | P1 |
| Observability | Basic health endpoint and CI | Metrics, traces, central logs, alerting, readiness/liveness and SLOs | P1 |
| Localization | Chat language selector for English/Bangla | Full UI i18n, translated validation/errors, locale-aware dates/numbers, Bangla OCR evaluation | P2 |
| Model evaluation | No evaluation suite found | Versioned evaluation sets, groundedness, leakage, safety, bias and regression gates | P1 |

## 4. Database and persistence findings

Current schema initialization is implemented directly in `backend/app/core/db.py` using `CREATE TABLE IF NOT EXISTS`. The current integration test checks only five tables: `tenants`, `users`, `ai_documents`, `financial_alerts` and `audit_events`.

### Required changes

1. Introduce Alembic and versioned migrations; do not evolve production schema through startup DDL.
2. Define institution, department, user, role, permission and role assignment entities.
3. Add tenant ownership and foreign-key constraints consistently to every tenant-owned table.
4. Enable and test PostgreSQL RLS policies; set tenant context transaction-locally and fail closed if missing.
5. Add unique constraints with tenant scope where appropriate. The current global unique constraint on `users.email` may not fit independent institution identity domains.
6. Add indexes for tenant/time/status and frequently queried references.
7. Add retention, archival and deletion policies appropriate to each data class.
8. Use object storage for documents and keep metadata/checksums in PostgreSQL.
9. Add pgvector only alongside an ACL-aware retrieval design and retrieval tests.

## 5. Backend and API findings

### Current backend surface

The current routes are concentrated in `backend/app/main.py`:
- `POST /api/v1/auth/login`
- `GET /api/v1/me`
- `POST /api/v1/ai/chat`
- `POST /api/v1/documents`
- `POST /api/v1/financial/transactions/analyze`
- `GET /api/v1/financial/alerts`
- `PATCH /api/v1/financial/alerts/{alert_id}`
- `GET /api/v1/admin/overview`

### Required backend refactoring

- Split routes into versioned module routers.
- Add domain services and repositories; avoid mixing SQL, policy and HTTP concerns in one route file.
- Add explicit Pydantic request/response schemas for every endpoint.
- Add consistent pagination, filtering, error codes, correlation IDs and idempotency where relevant.
- Add authorization checks at resource level, not only role name.
- Add asynchronous jobs for OCR, embeddings, report generation and bulk ingestion.
- Add integration contracts for core banking, CRM and external identity providers.
- Add API contract tests and OpenAPI compatibility checks.

## 6. Frontend findings

The current frontend is a single `frontend/app.vue` containing login and chat controls. There is no dedicated module navigation, route structure, admin screens, data tables, review queues or bilingual localization framework.

### Required frontend structure

```text
frontend/
  app/
    pages/
      index.vue
      dashboard.vue
      assistant/
      banking/
      fraud/
      risk/
      compliance/
      documents/
      knowledge/
      support/
      administration/
      governance/
    components/
    layouts/
    middleware/
    composables/
    plugins/
  modules/
    assistant/
    banking/
    fraud/
    risk/
    compliance/
    documents/
    knowledge/
    support/
    administration/
    governance/
  i18n/
  services/
  types/
  tests/
```

Implement permission-aware navigation, secure authentication state, loading/error/empty states, audit-friendly confirmation dialogs, keyboard accessibility and Bangla/English localization.

## 7. AI / RAG findings

The current AI adapter sends one prompt to a configured Ollama model. The chat route concatenates up to five latest plain-text documents belonging to the token tenant. This is **document-context prompting, not a complete RAG implementation**.

Required work:
- Provider interface and model registry.
- Model allowlists and deployment health.
- Prompt templates with immutable versions.
- Conversation and execution trace persistence.
- Document parsing, chunking and embedding jobs.
- pgvector/hybrid retrieval with tenant and document ACL filters applied before context construction.
- Citation IDs and source snippets.
- Prompt injection and data exfiltration tests.
- Bangla and English evaluation sets.
- Model version pinning, model cards, evaluation and approval before production use.

## 8. Security findings and release blockers

The repository documentation already identifies several starter limitations. The following must be treated as production blockers:

1. Replace the custom HMAC token implementation with a reviewed OIDC/OAuth2 identity solution and audited token validation.
2. Implement MFA, refresh-token rotation, revocation and session controls.
3. Implement PostgreSQL RLS and automated cross-tenant isolation tests.
4. Replace role-name checks with granular, tenant-aware permissions.
5. Add durable, tamper-evident audit retention.
6. Add secrets management and KMS/HSM-backed key lifecycle.
7. Configure TLS termination, network segmentation and strict service exposure. The production Compose currently publishes API and frontend ports directly; deployment must be behind a hardened TLS ingress/reverse proxy and firewall.
8. Add document malware scanning, safe parser isolation, upload limits and content-type validation.
9. Add rate limiting, abuse controls and request size limits.
10. Conduct threat modeling, SAST/DAST and independent penetration testing.
11. Validate every financial model against approved data and institutional model-risk governance.
12. Keep real financial data and production decisioning out of the current starter until the controls are independently reviewed.

## 9. CI/CD and operations assessment

### Existing strengths

The current GitHub Actions workflow includes:
- Backend unit tests.
- PostgreSQL integration job.
- Nuxt production build.
- Playwright Chromium, Firefox and WebKit tests.
- pip-audit, npm audit and Trivy filesystem scans.
- Docker image builds and Trivy image scans.
- GHCR publishing on successful pushes to `master`.
- Opt-in production deployment gate.

The reviewed workflow has a meaningful CI baseline. The passing run is evidence that the current starter passes its configured checks, not evidence of module completeness or production security certification.

### Remaining CI/CD and operations gaps

- Add migration-upgrade tests from the previous released schema.
- Add cross-tenant, permission and API security regression suites.
- Add AI/RAG evaluation as a release gate.
- Add SBOM generation, image signing and provenance/attestation.
- Pin third-party GitHub Actions to reviewed immutable SHAs where required by organizational policy.
- Add staging deployment and smoke tests.
- Add production post-deploy health checks, rollback strategy and deployment verification.
- Add backup automation, restore drills, RPO/RTO targets and disaster recovery documentation.
- Add production reverse proxy/TLS, secrets rotation, monitoring and alerting.
- Align CI Node version with the Node 22 frontend Docker build/runtime and pin dependency lockfiles.

## 10. Prioritized implementation backlog

### P0 — Security and platform foundation (must precede real financial data)

| ID | Work item | Expected deliverable | Acceptance criteria |
|---|---|---|---|
| P0-01 | Alembic migration foundation | Versioned schema and migration workflow | Fresh install and upgrade tests pass |
| P0-02 | Institution control plane | Institution/department provisioning | Tenant lifecycle is audited and privileged |
| P0-03 | Tenant isolation | RLS, tenant context, repository guards | Cross-tenant reads/writes are denied in integration tests |
| P0-04 | IAM | OIDC, MFA, sessions, revocation | Expired/revoked/unauthorized sessions fail |
| P0-05 | Permission engine | RBAC + resource-level permissions | Permission matrix is enforced at API and data layer |
| P0-06 | Audit foundation | Append-only events and protected archive | Sensitive actions are traceable and tamper-evident |
| P0-07 | Secrets/data protection | KMS integration, TLS and encryption policy | No default secrets; key and data lifecycle documented |
| P0-08 | Approval engine | Maker-checker workflow | Restricted actions require independent authorized approver |

### P1 — AI and data foundations

| ID | Work item | Expected deliverable | Acceptance criteria |
|---|---|---|---|
| P1-01 | AI Core provider interface | Ollama adapter + model registry | Model can be selected by policy and health |
| P1-02 | Prompt and trace management | Versioned prompts and AI execution traces | Every AI execution has model/prompt/request metadata |
| P1-03 | Document pipeline | Upload, scan, OCR, extraction, versioning | Supported files produce traceable extraction jobs |
| P1-04 | Private RAG | Chunking, embeddings, pgvector, ACL retrieval | Unauthorized chunks never enter model context |
| P1-05 | AI evaluation | English/Bangla benchmark and regression suite | Release gated on agreed quality/safety thresholds |
| P1-06 | Queue and object storage | Redis workers and private S3-compatible storage | Long jobs are retryable and observable |
| P1-07 | Frontend foundation | Nuxt route/module layout and localization | Permission-aware navigation and locale switching work |

### P2 — Financial modules

| ID | Work item | Expected deliverable | Acceptance criteria |
|---|---|---|---|
| P2-01 | Banking Intelligence | Controlled transaction ingestion and analytics | Reconciled source totals and tenant isolation tests |
| P2-02 | Fraud Detection | Rules + validated model + case management | Explainable alerts and analyst review workflow |
| P2-03 | Risk Assessment | Credit/operational assessment workflow | Versioned factors, validation and human review |
| P2-04 | Compliance AI | AML/KYC assistance and compliance cases | Evidence-linked outputs and authorized approval |
| P2-05 | Reporting | Scheduled reports and exports | Access-controlled, audited report generation |

### P3 — Customer support and enterprise operations

| ID | Work item | Expected deliverable | Acceptance criteria |
|---|---|---|---|
| P3-01 | Customer Support AI | Customer-safe chat, tickets, handoff | No cross-customer or internal data leakage |
| P3-02 | AI Administration | Model/user/role/policy/quota management | Admin actions are scoped and audited |
| P3-03 | Audit & Governance UI | Search, approvals, reports | Read-only audit access and approval separation |
| P3-04 | Observability | Metrics, logs, traces and alerts | Service health and key SLOs visible |
| P3-05 | Production operations | Staging, rollback, DR and incident runbooks | Restore and rollback drills pass |

## 11. Recommended implementation sequence

1. **Do not start by building all 11 UIs.** First complete P0 security and data foundations.
2. Establish module boundaries in the current modular monolith; avoid premature microservices.
3. Build Sovereign AI Core and Document Intelligence.
4. Build Knowledge Management and the Financial AI Assistant on top of access-controlled RAG.
5. Implement Banking Intelligence ingestion and reporting.
6. Add Fraud Detection and Risk Assessment as decision-support workflows with human review.
7. Add Compliance AI, then Customer Support AI.
8. Complete administration, governance, observability and production hardening.

## 12. Definition of done for each module

A module is complete only when it has:
- Database migration and tenant ownership rules.
- Backend router, schemas, service and repository.
- API authorization and resource-level access checks.
- Frontend pages and permission-aware navigation.
- Audit events for sensitive actions.
- Unit, integration and cross-tenant tests.
- API and user documentation.
- Monitoring and error handling.
- Security review and documented limitations.

AI modules additionally require approved evaluation datasets, model/version traceability, grounding/citation tests, leakage tests and documented human oversight.

## 13. Final conclusion

The current repository is a useful **Phase 0 development starter** with a working CI/CD baseline. It is not yet the 11-module Sovereign AI platform described in the target architecture.

The immediate engineering priority is **P0: migrations, tenant isolation/RLS, IAM, granular authorization, audit integrity and approval workflows**. Only after these foundations are tested should the project process real institutional or customer financial data.

**No production deployment or production-readiness certification is implied by this analysis.**
