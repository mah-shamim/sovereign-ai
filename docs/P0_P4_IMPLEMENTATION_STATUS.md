# P0–P4 implementation status — Red Team workstream

**Status:** Active engineering work; not production approved.  
**Branch:** `roadmap/p0-p4-business-domains`  
**Baseline:** merged PR #5 and its green CI.  
**Scope:** shared security foundation and first institutional domain workflows.

## Work delivered in this branch

### P0 — security foundation increments
- Added shared PostgreSQL-backed login throttling state keyed by HMAC digests of normalized email and client IP. Five failures in a 15-minute window lock the key for 15 minutes. Successful authentication clears both keys. State is shared across API replicas (unlike in-process counters).
- Added integration coverage for throttle, lockout and reset behavior.
- Added a read-only tenant audit-chain verification endpoint (`GET /api/v1/audit/verify`) with explicit reporting of legacy unhashed records and tamper detection. Access is gated by the existing `audit.read` permission.
- Added MFA recovery codes: ten random one-time codes are returned once, only hashes are stored, successful use consumes a code, and regeneration invalidates prior codes.
- Existing tenant RLS, RBAC, MFA, session revocation, maker-checker and append-only audit controls remain the baseline.
- Still required: OIDC/SAML, secure password/account recovery, MFA key rotation, external WORM/SIEM export and independently hosted audit verification, full approval policy enforcement/expiry/multi-approver, security assessment.

### P1 — AI platform and document lifecycle
- Existing AI Core/Ollama, prompt versions, evaluation endpoint, private RAG, document ACL and async ingestion remain the base.
- Updated worker claim logic to reclaim jobs with stale running leases older than five minutes.
- Added ClamAV INSTREAM scanning before document text extraction or database persistence. Scanner errors fail closed (503), detected malware is rejected (422), oversized uploads are rejected (413), and production configuration refuses to start unless scanning is enabled. Docker Compose includes an internal-only ClamAV service with a persistent signature database volume.
- Scanner tests cover clean, infected, unavailable and explicitly disabled outcomes.
- Added local bilingual OCR for scanned PDF pages and PNG/JPEG/TIFF images using Tesseract with English and Bengali language data. Native PDF text is preserved; only pages with insufficient text are OCRed. Scanned PDFs are bounded to 30 pages; images are bounded to 40 million pixels; each OCR operation has a 15-second timeout. The existing 12 MiB upload cap remains in force. Documents are not sent to external OCR services.
- Added tests for Bengali/English scanned PDF text, image OCR and OCR page-limit enforcement.
- Added bilingual Bengali/English OCR for scanned PDFs and images, with bounded pages/pixels/timeouts.
- Added encrypted tenant-scoped quarantine, audited review/legal-hold controls and an isolated two-phase retention worker.
- Still required: S3-compatible object storage/replication, DLP, department/time-bound ACL, persistent model registry, approval and release lifecycle for prompts/models, benchmark datasets and performance evaluation.

### P2 — business domain workflows added
Migration `0004_business_domains` creates tenant-RLS protected:
- Banking accounts and transaction records, including account ownership validation, currency matching, positive amounts, unique external references and append-only-style transaction creation API.
- Compliance case queue with KYC/AML/sanctions/PEP/regulatory case types, severity and workflow status.
- Customer support ticket queue with channel, priority and status.
- Fraud investigation cases with reason evidence and analyst disposition.
- Risk assessment records with model version, validation status and human review state.

New endpoints are registered under `/api/v1`:
- `POST/GET /banking/accounts`
- `POST/GET /banking/transactions`
- `POST/GET/PATCH /compliance/cases`
- `POST/GET/PATCH /support/tickets`
- `POST/GET /fraud/cases` and `PATCH /fraud/cases/{case_id}`
- `POST/GET /risk/assessments` and `POST /risk/assessments/{assessment_id}/review`

All endpoints require explicit permissions and use tenant-scoped DB sessions. Sensitive create/update actions append audit events. These are domain workflow foundations, not production core-banking connectors, AML screening integrations or customer channel integrations.

### P1 — quarantine retention and legal hold
- Malware-positive uploads are stored as AES-256-GCM encrypted evidence on a private persistent Docker volume, with tenant-RLS metadata and SHA-256 evidence hashes.
- Added permission-gated metadata review and legal-hold controls; placing/releasing a hold requires a reason and emits a hash-chained audit event.
- Added an isolated retention worker with a recoverable two-phase purge. Expired records under legal hold are excluded; file deletion and metadata deletion are audited.
- Remaining: S3-compatible object storage/replication, backup/restore tests, DLP, key rotation, evidence integrity verification, legal-hold expiry policy and operational alerting.

### P3 — decision-support safety
- Risk assessments store model version, explicit validation state, reasons and human decision.
- New assessments default to `unvalidated` and `pending`; API explicitly says decision automation is not allowed.
- Fraud cases have a human investigation/disposition lifecycle.
- Existing transaction heuristic remains a prototype. It is not a validated model and must not block/approve/decline transactions.
- Still required: governed data pipelines, approved datasets, independent validation, calibration/backtesting, fairness/drift monitoring, reason-code validation, model cards, override analysis and documented human decision policy.

### P4 — release readiness
- This branch adds schema-level tenant isolation assertions and login-throttle integration coverage.
- CI is required to verify the branch before merge.
- Still required: end-to-end workflows for each module, bilingual acceptance, load/chaos tests, backup/restore and DR exercise, external penetration test, threat-model review, operational alerting/SLOs, regulatory/legal approval and explicit deployment authorization.

## Current 11-module maturity

| Module | Status after this branch | Remaining acceptance work |
|---|---|---|
| Sovereign AI Core | Partial | model registry/lifecycle, provider policy, quota, observability, sandbox, governance |
| Financial AI Assistant | Partial | persistent threads, citations/feedback, handoff, safe tool workflow and UX |
| Banking Intelligence | Foundation added | CBS/ledger integration, reconciliation, statement ingestion, reporting, idempotency and operations |
| Fraud Detection AI | Case workflow added; model prototype | streaming features, validated model, investigator evidence, drift/false-positive control |
| Risk Assessment AI | Assessment workflow added; unvalidated | validated/calibrated models, backtesting, governance and independent review |
| Compliance AI | Case workflow added | KYC/AML/sanctions/PEP provider integrations, screening, monitoring rules and regulatory reports |
| Document Intelligence | OCR + encrypted quarantine foundation | object storage/replication, DLP, automated document versioning, key rotation and evidence export |
| Knowledge Management | Partial | connectors, curation lifecycle, hybrid search, freshness and bilingual benchmark |
| Customer Support AI | Ticket workflow added | channel integration, identity-safe context, agent handoff, SLA and quality monitoring |
| AI Administration | Partial | institution/user/role console, policy/model controls, quotas, key lifecycle |
| Audit & Governance | Hash-chained audit + retention/legal-hold foundation | external WORM/SIEM, independent verifier, model governance and evidence export |

## Data and safety boundaries
- Tenant RLS is not a substitute for per-resource authorization; both are required.
- Do not store real customer account numbers, national identifiers, credentials, payment card data or regulated financial documents in development/test environments.
- Do not connect a production core-banking system until integration contracts, network controls, credentials, reconciliation and incident runbooks are approved.
- AI outputs are advisory. Human authorization remains mandatory for financial decisions and actions.
- A passing CI run proves only the checks that the workflow actually executes. It does not prove regulatory compliance or penetration-test readiness.

## Release gate
Do not merge or deploy until the branch CI is green and the PR diff is reviewed. Do not deploy production without explicit owner approval.
