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
- Added S3-compatible private object storage adapter with AES-256-GCM-before-upload, opaque tenant-scoped object keys and production TLS enforcement. Added verified filesystem-to-S3 migration and operator-run encrypted backup/isolated-restore exercises in the current follow-up branch. Still required: automated scheduled backup orchestration, provider replication/versioning/Object Lock validation, DLP, department/time-bound ACL, persistent model registry, prompt/model approval lifecycle, bilingual benchmarks and performance evaluation.

### P2 — business domain workflows added
Migration `0004_business_domains` creates tenant-RLS protected:
- Banking accounts and transaction records, including account ownership validation, currency matching, positive amounts, unique external references and append-only-style transaction creation API.\n- Banking transaction ingestion now uses the tenant-scoped unique external reference as an idempotency key: an exact retry returns the original transaction ID without creating another row, while reuse with changed transaction data returns HTTP 409. The PostgreSQL integration test exercises duplicate retries and conflicting payloads.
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
- Added S3-compatible object storage adapter, encrypted object migration with encrypted-byte and decrypted-plaintext SHA-256 verification, and manual backup/isolated-restore verification tools. Still required: automated backup scheduling, provider replication/versioning/Object Lock evidence, DLP, key rotation, legal-hold expiry policy and operational alerting.

### P3 — decision-support safety
- Risk assessments store model version, explicit validation state, reasons and human decision.
- New assessments default to `unvalidated` and `pending`; API explicitly says decision automation is not allowed.
- Fraud cases have a human investigation/disposition lifecycle.
- Existing transaction heuristic remains a prototype. It is not a validated model and must not block/approve/decline transactions.
- Still required: governed data pipelines, approved datasets, independent validation, calibration/backtesting, fairness/drift monitoring, reason-code validation, model cards, override analysis and documented human decision policy.

### P4 — release readiness
- This branch adds schema-level tenant isolation assertions and login-throttle integration coverage.
- CI is required to verify the branch before merge.
- Still required: full end-to-end application plus database/object-store DR exercise, automated backup scheduling, load/chaos tests, external penetration test, threat-model review, operational alerting/SLOs, regulatory/legal approval and explicit deployment authorization.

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


### P1 — verified object migration and backup/restore tooling (current PR)
- Added `app.scripts.migrate_quarantine_to_s3`: read-only dry-run by default; `--apply` performs non-destructive copy; UUID/path validation; AES-GCM decryption and plaintext SHA-256 verification; destination ciphertext checksum verification; existing matching objects are idempotently accepted and mismatches are never overwritten. Source files and DB metadata are not changed.
- Added `app.scripts.quarantine_backup`: operator-run encrypted backup copy to a distinct private bucket and restore-test copy to a third isolated bucket. Both re-read and verify encrypted-byte SHA-256 and decrypted plaintext SHA-256 against tenant metadata.
- Added tests for cross-tenant binding, tampered/wrong metadata checksums, source symlink/path rejection and backup payload verification.
- Fixed PR #11 CI regression: retention fail-closed error now retains the specific missing-volume diagnostic expected by the security test.
- Limitations: utilities are manual, not scheduled; restore exercise validates object recoverability only, not full database/application DR. No provider replication, WORM certification, or production cutover has occurred.


### P0 — approval expiry enforcement (PR workstream)
- Approval requests receive a database-enforced seven-day expiry timestamp; existing pending requests are backfilled from their creation time.
- Decision processing locks the tenant-scoped request, enforces maker-checker, and refuses decisions after expiry. The first attempted late decision transitions the request to `expired` and appends an audit event.
- Expiry is surfaced in approval list responses and indexed for pending-request operational queries.
- This is single-reviewer maker-checker with expiry, not multi-approver quorum, configurable action-specific policy, or automated background expiry scheduling.


### P0 — portable audit export and offline verification (PR workstream)
- Added a permission-gated, tenant-scoped paginated audit export endpoint. Pages are bounded to 500 events and include a chain anchor for continuation verification.
- Added a portable verifier and CLI (`python -m app.scripts.verify_audit_export export.json`) that checks event digests and chain continuity without database access.
- Legacy unhashed prefixes are reported as `legacy_only`; tampered payloads and chain breaks fail verification.
- This provides a portable export and independent offline integrity check, but does **not** itself deliver records to an external SIEM/WORM destination, digitally sign exports, or prove immutable retention. Operators must securely transfer exports and preserve a trusted chain anchor outside this database.


### P0 — signed portable audit export manifests (PR workstream)
- The audit export endpoint now optionally signs the complete canonical export page with Ed25519 when `AUDIT_EXPORT_SIGNING_PRIVATE_KEY` (base64-encoded 32-byte raw private key) and `AUDIT_EXPORT_SIGNING_KEY_ID` are configured.
- The export carries algorithm, key id, SHA-256 payload digest and detached Ed25519 signature. The offline verifier checks both the existing event hash chain and the manifest signature when given the trusted base64 public key.
- Example: `python -m app.scripts.verify_audit_export export.json --public-key-base64 "$AUDIT_EXPORT_VERIFY_PUBLIC_KEY"`. Legacy unsigned exports require the explicit `--allow-unsigned` flag.
- Keep the private key in a dedicated secret manager/KMS and distribute the public key through an independently authenticated channel. Rotate keys with overlapping trusted public keys and retain old public keys for historical exports.
- This is signed export integrity, not external SIEM/WORM delivery, timestamp authority, key custody certification, or proof of immutable retention. Signing is optional until deployment operators configure the dedicated key.


### P0 — durable external audit delivery outbox (PR workstream)
- Every audit append now inserts a tenant-scoped delivery row in the same database transaction as the hash-chained audit event. A rollback therefore rolls back both records.
- A dedicated Compose worker claims rows with PostgreSQL `FOR UPDATE SKIP LOCKED`, recovers stale leases, signs each event with the configured Ed25519 key, and sends JSON to an operator-configured HTTPS SIEM/WORM gateway.
- Delivery requests include a stable `Idempotency-Key` derived from tenant and audit event. The gateway must deduplicate retries using this key.
- Non-2xx/network failures use exponential backoff (capped at one hour); after 12 attempts the row becomes `dead`. Error storage/logging records exception classes/status only, not response bodies or event contents.
- Configure `AUDIT_SIEM_WEBHOOK_URL`, `AUDIT_EXPORT_SIGNING_PRIVATE_KEY` and `AUDIT_EXPORT_SIGNING_KEY_ID` through deployment secrets. With no endpoint or signing key, the worker remains idle and rows accumulate for later delivery.
- This is at-least-once delivery: a gateway may receive duplicates if the remote side accepted a request but the worker did not record the response. The receiver must verify Ed25519 signatures and deduplicate idempotency keys.
- No vendor-specific SIEM adapter, receiver implementation, WORM retention policy, delivery SLA, alerting integration, or proof of immutable storage is included. Operators must monitor queued/dead row counts and protect signing keys.


## Red-team continuation — sanctions retrieval history (December 2026)

### P1 — bounded official-source retrieval and attempt history
- PR #45 adds bounded retries for transient network failures and HTTP 429/500/502/503/504 responses, using bounded exponential backoff. Permanent HTTP failures and parser/schema validation failures are not retried. Retrieval remains separate from import.
- PR #46 adds an optional JSONL attempt ledger via `--attempt-log` or `SANCTIONS_FETCH_ATTEMPT_LOG`. Entries record UTC timestamp, source ID, attempt number, outcome, error category, HTTP status and retry delay. Successful retrieval records payload SHA-256 and entry count. URL, response body, exception text, credentials and screened subject data are excluded. The file is created with restrictive permissions, symlink rejection, append and fsync.
- PR #47 fixes the JSONL record delimiter regression found by the red-team test run. Backend unit tests, PostgreSQL integration tests, Nuxt production build, dependency/source security scan and Chromium/Firefox/WebKit compatibility checks passed on the PR head. The merge commit is `42aaf89818393d2ef77f3e20020822701c457183`. The merge-commit CI and Docker Hub publication must be checked independently before release claims are made.
- The JSONL ledger is optional local operational evidence, not tamper-proof or centrally durable audit storage. Production operators must use a protected persistent volume, strict access controls, rotation/retention and independent integrity monitoring. Do not log raw sanctions payloads or subject data.

## Updated P0–P4 acceptance gates

| Priority | Acceptance gate still required before production | Evidence required |
|---|---|---|
| P0 Security | Independent penetration test; threat-model sign-off; KMS/HSM-backed key custody and rotation drill; external audit/WORM retention verification; tested incident response | Signed reports, key-rotation evidence, immutable retention proof, approved runbooks |
| P1 AI/data | Approved model/prompt registry and change control; bilingual benchmark and regression suite; data lineage/retention/DLP controls; operational observability and freshness alert routing | Versioned benchmark results, approval records, lineage evidence, alert delivery tests |
| P1 Sanctions | Jurisdiction-by-jurisdiction source-owner review; schema and legal update validation; protected durable attempt/audit storage; monitored freshness and manual escalation | Source register approvals, schema fixtures from authoritative publishers, monitoring evidence, analyst SOP |
| P2 Financial domains | Institution-approved CBS/ledger interfaces, reconciliation, idempotency under replay, customer/channel integration and regulatory reporting validation | Contract tests against institution sandbox, reconciliation reports, control-owner sign-off |
| P3 Decision support | Independent model validation, representative approved datasets, calibration/backtesting, fairness and drift monitoring, human override analysis | Model cards, validation reports, monitoring thresholds and human decision policy |
| P4 Release/operations | Full application+database+object-store DR exercise; load/chaos tests; SLO/alert validation; external security review; explicit release authorization | Restore evidence with measured RPO/RTO, test reports, on-call runbooks and owner approval |

## Sanctions legal and operational boundaries
- The source registry is not proof of exhaustive global coverage. There is no single universal sanctions list; jurisdictional and program scope must be explicitly governed.
- Screening matches are potential matches requiring trained human review. No automatic transaction rejection, account freeze, asset blocking or legal determination is authorized by these integrations.
- `downloaded_at` is retrieval time, not publisher content-update time. ETag and Last-Modified are publisher metadata, not cryptographic authenticity proofs. Freshness windows are operational warnings, not legal deadlines.
- A source marked `discovery_required` remains unresolved; absence of a verified public machine-readable feed does not prove that no official controlled-channel source exists.

## Release decision
P0–P4 remain **in progress**. A merged PR or green CI proves only the code and checks exercised by that workflow. External certification, legal review, operational resilience and institution-specific acceptance cannot be marked complete from repository evidence alone. No production deployment is authorized by this document.


## Latest red-team increments (2026-12-06)

The following follow-up changes landed after the original roadmap branch:

- PR #47 fixed the JSONL attempt-ledger record delimiter regression.
- PR #48 merged the current P0–P4 acceptance gates and clarified external evidence required for release.
- PR #49 replaced hard-coded production demo-bank bootstrap with configured BOOTSTRAP_TENANT_ID and BOOTSTRAP_TENANT_NAME; production configuration rejects demo tenant/name and the example-local bootstrap email. The bootstrap user and role assignment use the configured tenant.
- PR #50 adds regression tests for the production bootstrap guard and documents the production environment variables (pending CI/merge at the time this change was authored).

These are incremental controls, not a declaration that P0–P4 are complete. In particular:
- A configured application key ring is not equivalent to KMS/HSM custody, dual control, external key rotation drills or recovery validation.
- A signed SIEM outbox is not equivalent to independently verified WORM retention or an institution-operated SIEM acceptance test.
- Passing CI is not a penetration test, threat-model signoff, regulatory approval, DR exercise, or institution acceptance.
- Banking, compliance and risk workflows remain integration foundations until tested against approved institution sandbox systems and representative datasets.
- AI risk outputs remain decision support only until independent model validation, calibration, fairness/drift evaluation and approved human decision policies are evidenced.
- P4 requires reproducible app/database/object-store restore, load/chaos evidence, SLO alerting, security review and explicit release authorization.

**Release decision:** not production approved. No production deployment is authorized by these repository changes.


---

## Red Team implementation update — 2026-12-06

This section supersedes older branch/baseline notes above where they conflict with the
currently merged `master` history. It records repository-delivered capabilities, not
institutional certification.

### P0 — security foundation

- PR #49–50: configurable institution bootstrap; production rejects demo tenant/name and
  placeholder bootstrap email/password.
- PR #51: MFA key-rotation dry-run/apply reporting, legacy ciphertext and previous-key
  reference accounting, decrypt validation and tenant-scoped audit events.
- Existing foundations: tenant RLS, least-privilege DB role, MFA/recovery codes, login
  throttling, session revocation, maker-checker, hash-chained audit and signed delivery
  outbox.
- Still external: KMS/HSM custody and rotation drill, independent penetration test, threat
  model approval, external WORM retention proof, incident-response exercise.

### P1 — AI, data and document integrity

- PR #52: malformed/unknown citation tokens count against precision; duplicate/unknown
  source IDs fail closed; per-case and aggregate invalid-citation counts.
- Existing foundations: private tenant/ACL RAG, async ingestion, ClamAV fail-closed scanning,
  bounded Bengali/English OCR, encrypted quarantine, legal-hold and retention controls,
  S3-compatible encrypted object storage and verified operator-run migration/backup tools.
- Still external/unfinished: approved persistent model and prompt registry, bilingual
  representative benchmark, DLP, data-lineage/retention sign-off, scheduled backup and
  provider Object Lock/replication evidence.

### P2 — institutional workflows

- Tenant-isolated banking account/transaction, compliance, support, fraud and risk workflows
  are present. Banking transaction ingestion uses a tenant-scoped external-reference
  idempotency key and rejects changed-payload replays.
- Sovereign Demo Bank supplies synthetic-only records for these workflows; it is not a
  core-banking or payment-rail integration.
- Still required: institution-approved CBS/ledger connectors, reconciliation, statement
  ingestion, channel integration, regulatory-report validation and operational acceptance.

### P3 — decision support and model validation

- PR #54: deterministic binary classification diagnostics (confusion matrix, precision,
  recall, specificity, F1, accuracy), Brier score, expected calibration error and opt-in
  group diagnostics with small-group suppression.
- Output is explicitly diagnostic-only; automated financial decisions remain disallowed.
  Risk/fraud heuristics and demo scores remain unvalidated and advisory.
- Still required: approved representative datasets, temporal backtesting, independent model
  validation, calibration/fairness/drift review, model cards, override analysis and
  documented human decision policy.

### P4 — release and demonstration readiness

- PR #53: API/Ollama readiness checks and service startup dependencies.
- PR #56: Windows PowerShell and macOS/Linux one-command Docker Desktop launcher, local
  generated secrets, model bootstrap, idempotent synthetic seed, role-separated demo users,
  interactive human-review dashboard and Compose-overlay CI validation.
- PR #56 CI passed backend unit tests, PostgreSQL integration tests (including seed
  idempotency), Nuxt build, Chromium/Firefox/WebKit smoke tests, dependency/source security,
  GitGuardian and Docker image build/scans.
- Still required for production: full database/object-store/application DR exercise,
  load/chaos testing, production monitoring/SLO evidence, external security review,
  regulatory/legal acceptance and release-owner authorization.

### Local showcase

Run `./demo.ps1` from Windows PowerShell or `sh ./demo.sh` from macOS/Linux in the
repository root. The launcher creates ignored `.env.demo` with unique random secrets,
prints local-only role credentials, builds the stack, pulls `qwen2.5:3b`, seeds synthetic
records and waits for the seed job. See `docs/DEMO.md`.

The demo is intentionally isolated from real institutions, customer data, payment rails and
official sanctions data. Do not expose it publicly or reuse its credentials in production.

### Acceptance conclusion

Repository P0–P4 engineering foundations and a demonstrable synthetic environment have
advanced substantially, but **P0–P4 institutional production acceptance is not complete**.
External evidence listed above must be obtained before real financial/customer data,
production integrations or autonomous decisions are enabled.


---

## Release evidence update — 2026-12-06 (PR #59)

This update records the verified release state after merging the demo image-pin
compatibility fix. It does not change the production acceptance decision above.

### Verified repository and CI state

- PR #59 is merged into `master` at
  `37a054541292f79e9f5a185f72df6a52555b24cf`.
- PR #59 updates an existing local `.env.demo` image pin to the immutable
  demo image tag without rotating or replacing generated database, JWT, MFA,
  quarantine, or role-account secrets.
- The merge-commit CI run #263 completed successfully: backend unit tests,
  PostgreSQL integration tests, Nuxt production build, Chromium/Firefox/WebKit
  browser checks, dependency/source security scan, Docker image build/scan,
  and GHCR image publication all succeeded.
- The separate Docker Hub publication workflow run #39 completed successfully.
- The production deployment job was skipped. No production deployment occurred.
- There are no open pull requests at the time this evidence was recorded.

### Demo image references

The one-command demo launcher remains pinned to the immutable Docker Hub image
release `sha-151c7ed0c182`, produced from the demo application merge commit.
PR #59 makes existing local demo environment files converge to that pin while
preserving local secrets. The PR #59 master CI also published the current
master API and web images to GHCR under the merge commit SHA.

### P0–P4 decision

The latest merge and green CI increase repository evidence but do not close
institutional acceptance gates:

- **P0:** KMS/HSM custody, independent penetration test, approved threat model,
  external WORM/SIEM retention proof, and incident-response exercise remain
  institution/operator evidence.
- **P1:** scheduled encrypted database/object-store backup, provider replication
  and Object Lock evidence, DLP, approved model/prompt registry, and a
  representative Bengali/English benchmark remain outstanding.
- **P2:** CBS/ledger sandbox contract tests, reconciliation, statement/channel
  integration, and regulatory-report sign-off require an actual institution.
- **P3:** independent model validation, approved representative datasets,
  calibration/backtesting, fairness/drift evidence, and human decision policy
  remain outstanding.
- **P4:** full application/database/object-store restore with measured RPO/RTO,
  load/chaos testing, operational SLO/alert routing, external security review,
  and explicit release-owner approval remain outstanding.

### Operational guardrails

- Keep the demo bound to localhost and use only synthetic records.
- Do not import real customer, identity, payment, or regulated financial data.
- Do not treat a successful CI run or container publication as regulatory,
  security, model-risk, or disaster-recovery certification.
- Do not automatically reject transactions, freeze accounts, or block assets
  based solely on AI or sanctions potential matches.
- Production deployment remains disabled until the institution supplies and
  approves the required external evidence and explicitly authorizes release.


## Red Team follow-up — production quarantine storage gate

The production configuration now fails closed unless quarantine evidence storage is
configured for S3 with TLS verification enabled. It requires non-empty primary,
backup, and isolated restore-test bucket names, and rejects any bucket aliasing.
An optional S3-compatible endpoint must use HTTPS. This gate does not create
buckets, configure IAM/Object Lock/replication, schedule backups, or prove restore
success; operators must provision and independently verify those controls.

Automated tests cover filesystem rejection, disabled TLS, insecure endpoints,
missing bucket targets, bucket aliasing, and the AWS-managed endpoint case.


## Red Team follow-up — encrypted PostgreSQL backup worker

- Added an opt-in PostgreSQL 16 Compose backup profile. It streams `pg_dump`
  directly through client-side AES-256-GCM; plaintext dumps are never written to
  disk. The encrypted temporary archive is authenticated before S3 upload.
- Added an isolated database-backup bucket requirement, TLS verification,
  32-byte encryption-key validation, and a minimum backup interval in the
  production startup gates.
- Added focused tests for authenticated streaming encryption, tamper detection,
  malformed envelopes, credential handling, and production configuration.
- Added operations instructions for enabling the worker and performing an
  encryption dry-run.

Not yet certified: provider IAM/workload identity, KMS/HSM custody and key
rotation, bucket versioning/Object Lock/replication, retention policy, monitored
backup freshness, and an isolated full PostgreSQL/application restore with
measured RPO/RTO. The backup worker is opt-in and requires operator-provisioned
cloud credentials and storage; no external cloud resources were created here.


## Red Team continuation — isolated encrypted database restore verification

- PR #63 hardened the PostgreSQL 16 backup worker image after Trivy reported inherited
  gosu, Debian package and Python setuptools findings. The merge commit
  68757252e64d01743d2ea2306cbc8804139c358e passed the full CI workflow, including
  backup-worker image Trivy scan; the master Docker Hub publication workflow also
  completed successfully.
- The follow-up restore verifier authenticates the complete AES-256-GCM object before
  starting pg_restore, streams plaintext through stdin (never a plaintext disk file),
  requires a separately provisioned database name ending in _restore_test, does not
  drop/clean the target, and checks that restored user tables exist.
- Tests cover target database isolation naming, credentials excluded from process
  arguments, no destructive pg_restore flags, and tampered ciphertext rejected before
  pg_restore is invoked.
- Operator instructions are in docs/OPERATIONS.md.

This is an operator-run restore verification primitive, not evidence that a restore has
actually been performed against an institution's cloud bucket. It does not prove
row-count reconciliation, tenant RLS correctness, application workflow recovery,
point-in-time recovery, replication, retention, measured RPO/RTO, or KMS/HSM custody.
A real isolated restore exercise and signed evidence remain mandatory before P4 DR
acceptance. No production deployment is authorized.
