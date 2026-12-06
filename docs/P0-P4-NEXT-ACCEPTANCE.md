# P0-P4 next acceptance increment

## P0 — access and key governance
- Provider contract metadata now rejects malformed identifiers, unsafe sandbox URLs, incomplete/raw secret references, invalid capabilities, malformed/injected HTTP header names, duplicate signature/idempotency headers, and invalid clock-skew values.
- Payment command envelope validation rejects non-string fields, non-ASCII currency codes, and unbounded/non-printable idempotency keys.
- These checks are local validation only; they do not resolve secret references or enable live provider access.
- KMS/HSM custody, independent rotation/recovery drill, external penetration test and WORM audit proof remain external acceptance requirements.

## P1 — data governance
- Added a baseline bilingual text redactor and expanded format heuristics for common provider credentials, multiline PEM private keys, Bangladesh mobile numbers (Bangla and ASCII digits), email addresses and long numeric identifiers.
- Added a synthetic regression corpus (16 positive / 10 negative fixtures); this is not a representative institutional DLP benchmark.
- Added an aggregate labelled-corpus evaluator and bounded JSONL CLI that reports confusion matrix, precision, recall, specificity, F1 and accuracy without emitting input text. No approved institutional corpus has been supplied or evaluated.
- Added a hash-chained dataset lineage reference implementation and durable tenant-scoped PostgreSQL lineage store.
- Production acceptance still requires an approved representative corpus, independently reviewed labels, confidence intervals, false-positive/negative review, durable operational integration, and external WORM retention evidence.

## P2 — provider contracts and reconciliation
- Provider-neutral contract metadata validates HTTPS sandbox URLs, secret references, webhook signature header and idempotency header.
- Payment envelope validation is local only; no request is sent and no ledger write is made.
- Finance company directory snapshot: Bangladesh Bank NBFC Statistics Oct-Dec 2024 lists 35 institutions (3 public and 32 private).
- PSP/PSO names and MFS interoperability participants are time-stamped public metadata, not API permissions.
- Every provider still needs its own official API schema, signed onboarding, sandbox credentials, mTLS and UAT.

## P3 — model governance
- Added versioned model release metadata, SHA-256 artifact/prompt hashes, benchmark gate, maker-checker approval, activation and rollback logic.
- Durable governance store and tenant RLS exist; production caller wiring and independent model validation remain separate acceptance gates.
- Approved datasets, temporal backtesting, calibration/fairness/drift and production audit retention remain outstanding.

## P4 — operational resilience
- A bounded localhost-only synthetic load harness and authenticated low-cardinality HTTP metrics endpoint are implemented.
- CI validates the load harness but does not constitute an institution-scale measured load test.
- This does not claim measured capacity, chaos, RPO/RTO or disaster recovery acceptance.
- Execute institution-approved load/chaos tests and a full backup restore drill in an isolated environment; record measured outcomes before acceptance.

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
