# Institution onboarding and API integration blueprint

## Purpose and safety defaults

This repository is preconfigured for future institution onboarding, not connected to a real institution. The accompanying `config/institution.example.yaml` is a placeholder contract. Every external integration is disabled, mode is `mock`, live writes are prohibited, and production deployment remains disabled. Replace placeholders only in an institution-controlled deployment and secret manager. Never commit real credentials or customer data.

The demo tenant and all demo records remain synthetic and must never be mixed with a customer tenant. Create a new tenant and institution-specific database/object-store namespace for each institution. Do not import the demo seed into a real tenant.

## Supported integration boundaries

Implement each provider behind a versioned adapter; business services must not call provider APIs directly.

| Adapter | Required normalized operations | Safety |
|---|---|---|
| Core banking / CBS | account lookup, balance snapshot, transaction search, payment instruction submission/status | Read-only by default; payment submission requires maker-checker and idempotency |
| AML case management | alert ingest, case lookup/update, evidence reference | Human disposition only |
| KYC/customer due diligence | customer profile, verification status, document metadata | PII minimized; never log document contents |
| Sanctions/PEP | screening request/result, provider list/version metadata | Potential matches are review alerts, never automatic guilt/block/freeze |
| Trade finance | LC lookup/status, document metadata, amendments | Issuance/amendment/payment requires dual approval |
| Lending/LOS | application/facility lookup, schedule, repayment status | No automated credit decision or disbursement |
| SIEM | signed audit event delivery and acknowledgement | Fail closed for required audit delivery according to institutional policy |

Each adapter must expose provider name/version, correlation ID, idempotency key, request timestamp, response timestamp, normalized status, provider reference, and a redacted error category. Preserve original provider payload only in approved encrypted evidence storage with access controls and retention policy.

## Transport and credential contract

- HTTPS with TLS 1.2+ (prefer TLS 1.3), certificate verification and institution-approved mTLS where supported.
- OAuth 2.0 client credentials or institution-approved equivalent; least-privilege scopes, short-lived tokens and rotation.
- Store secrets and private keys only in the institution's secret manager/HSM-backed service. YAML contains secret references, never secret values.
- Network egress allowlist must be explicit; deny arbitrary destinations, redirects to unapproved hosts, and metadata/private-network access except approved private endpoints.
- Enforce connect/read deadlines, response-size limits, bounded retries only for safe/idempotent operations, exponential backoff with jitter, circuit breakers and rate limits.
- Do not retry non-idempotent writes unless provider idempotency semantics are contract-tested.
- Redact Authorization, cookies, access tokens, account numbers, national IDs and document content from logs/traces.
- Validate provider certificates, JSON schemas, timestamps, currency/decimal precision, pagination, duplicate references and webhook signatures.

## Canonical event and reconciliation contract

Normalize provider events into versioned envelopes containing: `schema_version`, `institution_id`, `tenant_id`, `provider`, `provider_event_id`, `event_type`, `occurred_at`, `received_at`, `correlation_id`, `idempotency_key`, `data_classification`, and `payload`.

Use decimal arithmetic for money; never binary floating point. Preserve source currency and provider reference. Enforce unique (institution, provider, provider_event_id) ingestion. Handle out-of-order events using provider sequence/version and explicit correction events; never silently overwrite ledger history.

Daily reconciliation must compare opening balance + credits - debits = closing balance, transaction counts, total debits/credits by currency, reversals, pending items and provider control totals. Quarantine mismatches for human investigation; do not auto-post balancing entries. Retain signed reconciliation reports and approvals.

## Webhooks

Require provider signature verification (HMAC or asymmetric signature as specified), timestamp tolerance, replay protection, unique event IDs, strict schema validation and bounded body size. Persist verified event metadata before acknowledging. Reject unsigned, stale, duplicate or malformed messages. Keep webhook secrets in secret manager and rotate with overlap windows.

## P0–P4 institution readiness evidence

### P0 — Security and tenancy
- Approved threat model, data-flow diagram, tenant isolation tests including cross-tenant negative tests.
- Independent penetration test with all critical/high findings remediated or formally risk-accepted.
- MFA, session revocation, maker-checker, privileged access review and incident response exercise.
- KMS/HSM key ownership, key policy, separation of duties, rotation/recovery evidence and CloudTrail/SIEM delivery.
- Immutable audit retention/Object Lock and verified audit export signatures.

### P1 — Data and AI controls
- Signed data-processing agreement, legal basis, data residency, classification, retention/deletion and data-subject request process.
- Approved data inventory, lineage, source licensing/consent, DLP rules and PII minimization.
- Malware scanning and quarantine fail-closed; encrypted storage and access audit.
- Representative institution-approved Bangla/English benchmark, ground-truth approval, citation/ACL tests and documented model limitations.
- Backup restore drill in isolated environment with schema/migration, row-count, tenant-RLS and business-workflow reconciliation. Measure RPO/RTO; do not estimate them.

### P2 — Banking operations
- CBS/ledger sandbox contract tests before production credentials.
- Account/transaction pagination, currency, reversals, settlement dates, timezones, duplicate delivery and reconciliation test vectors.
- Loan, LC, payment and trade-finance workflows validated by business owners; all financial writes require maker-checker.
- Regulatory reports independently reconciled to source-of-record totals.

### P3 — Model governance
- Versioned model, prompt, retrieval configuration and policy registry with approval, rollback and tenant scope.
- Approved training/evaluation data, temporal backtesting, calibration, subgroup fairness, drift and override monitoring.
- Model cards, explainability evidence, human override and escalation policy.
- No autonomous sanctions disposition, credit approval, fraud conviction, payment release or account freeze.

### P4 — Reliability and operations
- Load, soak, failover and chaos tests with agreed capacity envelope.
- SLOs, alert routing, dashboards, on-call ownership, runbooks and incident severity matrix.
- Multi-zone/region recovery plan, tested restore and signed DR evidence.
- SBOM, image provenance/signature verification, vulnerability SLAs and release approval.

## Activation sequence

1. Create a new institution tenant and isolated storage namespaces; leave all integrations disabled.
2. Institution security, legal, data protection and business owners approve scope, data classification, retention, DPA and threat model.
3. Populate sandbox endpoints and secret references in the institution's deployment secret store.
4. Run adapter contract tests against provider sandbox using synthetic fixtures; validate schema/version, mTLS, OAuth, pagination, idempotency, webhook signature and rate limits.
5. Run read-only shadow ingestion; reconcile every record and control total with the system of record.
6. Obtain independent security, model-risk and operational sign-off.
7. Enable individual read scopes by change request; observe and reconcile.
8. Enable a write capability only after maker-checker, idempotency, rollback/compensation, reconciliation and business owner approval are tested.
9. Production activation requires an explicit institution release authorization and controlled deployment approval. This repository does not enable it automatically.

## Go-live checklist (must be completed by institution)

- [ ] Legal entity, jurisdiction, tenant ID and data residency approved
- [ ] DPA, lawful basis, retention, deletion and data-subject processes approved
- [ ] CBS/AML/KYC/sanctions/LOS/trade-finance API specifications and sandbox credentials received
- [ ] Secret manager, OAuth scopes, mTLS certificates and outbound allowlist configured
- [ ] Customer-managed KMS/HSM key policy, rotation and recovery drill signed
- [ ] Dedicated backup role, encrypted backup, isolated restore and RPO/RTO evidence signed
- [ ] CBS reconciliation and exception handling signed by finance operations
- [ ] AML/KYC/sanctions human-review procedures approved
- [ ] Loan/LC maker-checker and regulatory reporting approved
- [ ] Independent penetration test and audit findings dispositioned
- [ ] Model risk, bilingual benchmark, fairness and drift approvals completed
- [ ] Load/chaos, SLO, monitoring, on-call and DR exercises passed
- [ ] Institution change board authorizes production activation

Until every applicable item is evidenced, keep the institution in mock/sandbox mode and all write scopes disabled.
