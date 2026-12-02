# Sovereign AI — Red Team & 11-Module Completion Register

**Repository:** `mah-shamim/sovereign-ai`  
**Baseline branch:** `master`  
**Baseline commit:** `5671a6090332872fcfd2e6085c5a2adc55c90422`  
**Review type:** Source-tree, API, database, Docker, CI and security-control review  
**Classification:** Internal engineering review; not an independent penetration test or regulatory certification.

## Executive decision

**Status: NOT COMPLETE — NOT APPROVED FOR PRODUCTION FINANCIAL DATA OR AUTONOMOUS FINANCIAL DECISIONS.**

The repository has a meaningful platform foundation (FastAPI, Nuxt, PostgreSQL, Ollama, Alembic, tenant RLS, IAM/RBAC, MFA, approvals, append-only audit events, pgvector RAG, asynchronous ingestion, document ACL and CI). The existence of this foundation does not mean the approved 11 business modules are implemented.

The latest baseline CI run `46981177723` passed its backend unit tests, PostgreSQL/RLS integration tests, Nuxt build, Chromium/Firefox/WebKit smoke tests, dependency/source scan, Docker build and Docker image scans. Production deployment was skipped. These checks validate the current test suite and build pipeline, not all module requirements.

## Module completion matrix

Status definitions:
- **Partial:** A shared foundation or narrow feature exists; end-to-end module workflows are missing.
- **Prototype:** Demonstration/heuristic implementation only; not validated for institutional use.
- **Missing:** No meaningful end-to-end module implementation is present.

| # | Approved module | Baseline status | Evidence | Required completion work |
|---:|---|---|---|---|
| 1 | Sovereign AI Core | Partial | Ollama adapter, model inventory/health, prompt versioning, RAG and deterministic evaluation endpoint | Provider registry, model lifecycle/policy, routing/fallback, quotas, cost/latency controls, prompt approval, agent/tool sandbox, model registry, observability and formal evaluation gates |
| 2 | Financial AI Assistant | Partial | Basic chat endpoint and single chat UI | Persistent conversations, user-visible citations, feedback, case handoff, role-aware context, tool permissions, transaction-safe actions and human confirmation |
| 3 | Banking Intelligence | Prototype | Transaction request schema and a narrow analysis endpoint | Core-banking adapters, ledger/account domain, ingestion/reconciliation, balances/aggregates, reporting, idempotency, exception queues and operational dashboards |
| 4 | Fraud Detection AI | Prototype | Threshold-based `score_transaction()` and alert records | Validated model/features, streaming/velocity signals, case management, evidence, investigator workflow, feedback, drift monitoring, false-positive controls and explainability |
| 5 | Risk Assessment AI | Prototype | Small hard-coded threshold score | Defined credit/operational/liquidity risk domains, governed feature set, calibrated model, validation/back-testing, reason codes, assessment history, overrides and independent review |
| 6 | Compliance AI | Missing | No dedicated compliance API/domain workflow | KYC/AML profiles, sanctions/PEP screening integration, monitoring scenarios, case lifecycle, regulatory policy mapping, evidence, reporting, approvals and audit trail |
| 7 | Document Intelligence | Partial | PDF/DOCX/TXT/Markdown extraction, queued embedding and job status | Malware scanning, OCR, image/table extraction, private object storage, file retention, DLP/classification, versioning, quarantine and recovery |
| 8 | Knowledge Management | Partial | pgvector retrieval, tenant/document ACL and grounded Q&A | Knowledge-base lifecycle, connectors, metadata/hybrid search, reindex/version control, source freshness, ingestion governance, access review and Bangla/English benchmark |
| 9 | Customer Support AI | Missing | No dedicated support module | Customer identity boundary, ticket/case management, channel adapters, agent handoff, safe response policy, customer-data minimization, SLA/analytics and QA |
| 10 | AI Administration | Partial | Bootstrap administrator, role/permission foundation and overview endpoint | Tenant/institution provisioning, user/department/role CRUD, policy console, model/provider controls, quota/budget management, key lifecycle, configuration history and admin audit |
| 11 | Audit & Governance | Partial | Hash-chained tenant audit records, immutable DB triggers and maker-checker approval records | Independent chain verifier, external WORM/SIEM archive, retention/legal hold, multi-approver/expiry/delegation policy, governance register, model-risk approvals and evidence export |

## Red-team findings

### Critical / high priority

1. **Legacy chat route bypassed document ACL (critical).** The legacy `POST /api/v1/ai/chat` selected the latest five documents by tenant only and placed their contents into the prompt. It did not apply per-document grants. This allowed an otherwise authorized chat user to receive context from documents they could not read.
   - Remediation in this branch: route chat through the same ACL-filtered pgvector retrieval and untrusted-evidence prompt builder; return source references.

2. **Ingestion queue duplicated sensitive document text (high).** The upload API stored the full extracted document in both `ai_documents.content` and `document_ingestion_jobs.payload`.
   - Remediation in this branch: job payload is metadata-only; worker loads source content using tenant-scoped document lookup.

3. **Production Compose did not match the P1 runtime (high).** It used plain `postgres:16-alpine` although the P1 migration creates the pgvector extension, and it omitted the document worker.
   - Remediation in this branch: use `pgvector/pgvector:pg16` and add a worker service that waits for the migrated API to become healthy.

4. **ACL helper accepted a permission argument but did not enforce its level (high latent defect).** Its SQL treated read, write and admin grants as equivalent.
   - Remediation in this branch: read allows read/write/admin; write allows write/admin; admin requires admin. Added a focused regression test.

### Additional security and operational risks

- No enterprise OIDC/SAML federation, login rate limiting, lockout, password recovery or MFA recovery codes.
- MFA encryption-key rotation and operational recovery procedure are not implemented.
- Application hash-chain needs an independent verifier and external immutable archive; database-only controls do not protect against a privileged database/operator compromise.
- Maker-checker records do not execute or enforce every business action; approval expiry, multiple approvers and delegated approval policies remain incomplete.
- No antivirus/malware scanning, OCR, object storage, DLP or automated retention lifecycle for uploaded files.
- The evaluation endpoint is deterministic regression scoring, not a gold-standard bilingual benchmark or a validated fraud/credit model.
- No validated fraud or credit/risk model. Heuristic scores must never automatically block, approve, decline or price a financial transaction.
- No independent penetration test, threat-model sign-off, disaster-recovery exercise or regulatory/model-risk acceptance.
- Production deployment remains a separate explicit release gate.

## Definition of done — applies to every module

A module is **Complete** only when all applicable conditions are demonstrated:

1. Approved requirements and user journeys documented in English and Bangla.
2. Dedicated domain model, migrations, constraints, indexes and tenant ownership.
3. Versioned API contract, input validation, pagination and consistent error handling.
4. Authentication, permission checks and resource-level ACL on every read/write/action.
5. Tenant isolation proven with cross-tenant negative tests and PostgreSQL RLS.
6. Audit trail for sensitive reads, writes, decisions, overrides and administrative changes.
7. Human approval/separation-of-duties for high-impact financial actions.
8. Unit, integration, API contract, browser and abuse/security regression tests.
9. Failure handling: idempotency, retries, dead-letter/recovery, timeouts and concurrency controls as applicable.
10. Observability: structured logs, metrics, traces, alerts and operational runbooks.
11. Data classification, encryption, retention, deletion, backup and restore behavior documented.
12. Performance, load, accessibility and bilingual acceptance tests.
13. Security scan and independent review of high-risk controls.
14. No unresolved Critical/High findings; signed release evidence and explicit production approval.

## Required implementation sequence

- **P0 — close security foundation:** identity federation/recovery, rate limits, key rotation, external audit archive/verifier, approval enforcement, secure document ingestion, tenant/ACL regression coverage.
- **P1 — complete shared platform:** AI Core/model governance, document lifecycle, private knowledge/RAG, administration control plane, audit/governance console, async job reliability and observability.
- **P2 — implement business modules:** Financial AI Assistant, Banking Intelligence, Compliance AI, Customer Support AI.
- **P3 — validated decision support:** Fraud Detection and Risk Assessment with approved datasets, independent validation, drift/fairness monitoring, explainability and human decision controls.
- **P4 — release readiness:** full bilingual end-to-end acceptance, load/chaos/DR tests, external penetration test, threat-model sign-off and production deployment approval.

## Branch change validation

The code changes in this red-team branch are proposed remediations only until CI passes:
- ACL-filter legacy chat retrieval.
- Make text document ingestion use the same ACL and async worker pipeline.
- Keep source text out of ingestion job payloads.
- Enforce ACL permission levels.
- Align production Compose with pgvector and the document worker.
- Add a regression test for permission-level enforcement.

**Do not merge or deploy this branch solely because it was authored. Review the diff and require CI success first.**
