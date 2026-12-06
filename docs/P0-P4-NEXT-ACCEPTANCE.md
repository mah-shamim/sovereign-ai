# P0-P4 next acceptance increment

## P0 — access and key governance
- All provider integrations fail closed by default.
- Provider credentials are references to an institution-approved secret manager; raw secrets are rejected.
- Production enablement requires signed agreement, sandbox UAT, security approval and production approval evidence.
- KMS/HSM custody, independent rotation/recovery drill, external penetration test and WORM audit proof remain external acceptance requirements.

## P1 — data governance
- Added a baseline bilingual text redactor and expanded format heuristics for common provider credentials, multiline PEM private keys, Bangladesh mobile numbers (Bangla and ASCII digits), email addresses and long numeric identifiers.
- Added a synthetic regression corpus (16 positive / 10 negative fixtures) with explicit scope limits; this is not a representative institutional DLP benchmark; the expanded cases remain deterministic regex regression fixtures.
- Added a hash-chained dataset lineage reference implementation and durable tenant-scoped PostgreSQL lineage store.
- Production acceptance still requires an approved representative corpus, independently reviewed precision/recall and false-positive/negative measurement, durable operational integration, and external WORM retention evidence.

## P2 — provider contracts and reconciliation
- Provider-neutral contract metadata validates HTTPS sandbox URLs, secret references, webhook signature header and idempotency header.
- Payment envelope validation is local only; no request is sent and no ledger write is made.
- Finance company directory snapshot: Bangladesh Bank NBFC Statistics Oct-Dec 2024 lists 35 institutions (3 public and 32 private).
- PSP/PSO names and MFS interoperability participants are time-stamped public metadata, not API permissions.
- Every provider still needs its own official API schema, signed onboarding, sandbox credentials, mTLS and UAT.

## P3 — model governance
- Added versioned model release metadata, SHA-256 artifact/prompt hashes, benchmark gate, maker-checker approval, activation and rollback logic.
- Audit hash chain is implemented in the in-memory reference store only.
- Durable database persistence, database-enforced tenant RLS, migrations, independent model validation and production audit retention remain required.

## P4 — operational resilience
- This increment does not claim measured load, chaos, RPO/RTO or disaster recovery acceptance.
- Execute institution-approved load/chaos tests and full backup restore drill in isolated environment; record measured outcomes before acceptance.

## Directory accuracy notes
- Bangladesh Bank's current public Banks & FCs page reports 63 scheduled banks and 35 finance companies.
- The scheduled-bank name snapshot currently encoded in the registry does not yet enumerate all 63; this is explicitly a coverage gap, not a claim of completeness.
- The Oct-Dec 2024 NBFC report lists 35 names; verify against current Finance Company Act 2023 licence register before live onboarding.
- Interoperability participants are the 18-Aug-2026 Bangladesh Bank snapshot and may change.

## Sources
- https://www.bb.org.bd/en/index.php/financialactivity/bankfi
- https://www.bb.org.bd/pub/quaterly/nbfistat/nbfcs%20statistics_october_december_2024.pdf
- https://www.bb.org.bd/en/index.php/financialactivity/paysystems
- https://www.bb.org.bd/fnansys/paymentsys/mfs_interoperable_sts.pdf
