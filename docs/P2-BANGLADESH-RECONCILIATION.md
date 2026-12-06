# P2 — Bangladesh transaction reconciliation

The reconciliation helper compares supplied ledger and statement snapshots by transaction ID. It is read-only: it does not post, reverse, settle, or mutate ledger entries.

## Difference categories

- Missing in statement / missing in ledger
- Amount, currency, and transaction status mismatches
- **Reference mismatches**, reported independently from status mismatches
- Duplicate IDs on either input side

A transaction is included in `matched` only when amount, currency, status, and any two-present references agree. A missing reference on either side is treated as unavailable evidence, not proof of equality or mismatch; production policy may require stricter handling.

Any discrepancy makes `clean` false and `requires_review` true. These outputs are review signals, not automatic financial actions.

## Validation and limitations

Unit tests cover separate reference classification, simultaneous status/reference differences, and clean/mismatch behavior. Inputs are snapshots supplied by callers. This helper does not authenticate bank statements, validate provider signatures, establish completeness, handle FX/fees/value dates, or connect to live Bangladesh Bank, NPSB, BEFTN, BACPS, RTGS, bank, or MFS endpoints. Live access remains disabled pending official contracts, credentials, mTLS, provider sandbox tests, and operational approval.
