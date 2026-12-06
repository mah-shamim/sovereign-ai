# P0–P4 acceptance gates

This is the authoritative evidence checklist for an institution onboarding. A code change, passing CI, synthetic demo, or container publication is not institutional acceptance.

| Gate | Engineering baseline in repository | External evidence required |
|---|---|---|
| P0 Security | tenant RLS, MFA/session controls, maker-checker, audit and production guards | customer KMS/HSM custody, key ceremony/rotation, independent pentest, WORM retention, IR exercise |
| P1 Data/AI | private RAG controls, ingestion/quarantine, encrypted backup and KMS integration code | approved data/legal basis, DLP/retention, bilingual benchmark, full restore and measured RPO/RTO |
| P2 Banking | synthetic account/transaction, AML/KYC, risk/fraud, loan and LC workflows | provider sandbox certification, CBS/ledger reconciliation, regulatory/business signoff |
| P3 Governance | diagnostic scoring and evaluation foundations | approved model registry, independent validation, fairness/calibration/drift and model-risk approval |
| P4 Operations | Compose demo, CI, browser/security/image checks | load/chaos, SLO/alerts, DR, incident exercise, signed release approval |

## Release policy

- `production_deploy_enabled` remains false.
- No real institution endpoint, credentials, personal data or live financial write is configured in this repository.
- All integration adapters must default to disabled and read-only.
- No automated credit decision, payment release, sanctions disposition, account freeze or fraud conviction.
- Any external integration must pass sandbox contract tests and shadow reconciliation before read access is enabled.
- Any financial write must require idempotency, maker-checker, audit, provider acknowledgement and reconciliation.
- Acceptance evidence must identify institution, environment, date, test owner, approver, artifact hash and exceptions.
- A failed or missing evidence item blocks its gate; do not mark P0–P4 production-ready by inference.

## Evidence record template

| Field | Value |
|---|---|
| Institution / tenant | Pending |
| Environment / region | Pending |
| Gate | P0 / P1 / P2 / P3 / P4 |
| Test / evidence artifact URI and hash | Pending |
| Test owner / independent reviewer | Pending |
| Date and result | Pending |
| Exceptions / risk acceptance reference | Pending |
| Approver / change ticket | Pending |
