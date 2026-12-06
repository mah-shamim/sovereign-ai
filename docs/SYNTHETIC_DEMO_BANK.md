# Sovereign Demo Bank — synthetic portfolio

This is a deliberately fictional, isolated training and integration-test tenant.
Every seeded row is synthetic and tagged with `SYNTHETIC_DEMO_ONLY` in metadata
or evidence. Never import real customer records or use this seed in production.
The seed script refuses `ENVIRONMENT=production` and requires
`BOOTSTRAP_TENANT_ID=sovereign-demo-bank`.

## Portfolio target

The idempotent seed retains the original three showcase accounts and six showcase
transactions, then creates 100 generated accounts and 194 generated transactions.
The expected tenant totals are therefore **103 accounts** and **200 transactions**
(200 is a multiple of 20). Generated external references are stable so repeated
runs do not duplicate records.

The portfolio also includes:
- 25 additional AML, KYC, sanctions, PEP and regulatory review cases, alongside
  the original AML/KYC examples.
- 20 additional transaction risk assessments and 20 synthetic fraud investigation
  cases. Scores are illustrative rules-based values, not validated model outputs.
- 15 loan applications across personal, home, auto, agriculture, SME working
  capital and term-loan products. No application is auto-approved or disbursed.
- 10 letters of credit across sight, usance and standby types. They are draft,
  under-review or awaiting human issuance approval; no payment is executed.
- 15 linked investigations with synthetic findings and analyst action checklists.
- Existing support ticket and role-separated demo analyst accounts.

## Run

Use the repository's one-command demo launcher from the root directory:
- Windows PowerShell: `./demo.ps1`
- macOS/Linux: `sh ./demo.sh`

The launcher pulls the pinned demo images, runs migrations and seeds the demo
tenant. The first run requires internet access and enough Docker Desktop memory.

## Controls and limitations

- The seed is idempotent and tenant-scoped.
- The generated records use fictional customer, account, counterparty and
  beneficiary references; no actual sanctions-list match is asserted.
- AML/KYC/sanctions/fraud alerts are triage examples only. Potential matches and
  elevated scores require qualified human review; they do not freeze accounts,
  reject customers, or block transactions.
- Credit scores are unvalidated; all credit decisions require an authorized
  human credit committee. LC issuance, document acceptance and honouring require
  maker-checker approval and external trade-document verification.
- These scenarios test software workflows, not legal/regulatory compliance,
  real-world model accuracy, production data quality, or institutional readiness.
