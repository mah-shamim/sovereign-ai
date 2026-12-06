# Bangladesh financial institution integrations

## Included
- Dated public scheduled-bank directory snapshot from Bangladesh Bank, April-June 2026.
- Bangladesh Bank published MFS provider names and NPSB, BEFTN, BACPS and BD-RTGS rail identifiers.
- Fail-closed registry: no institution, MFS or payment rail is enabled for live access.
- Read-only reconciliation primitives using exact decimal arithmetic and exception reporting.
- Unit tests for matching, missing, duplicate, amount, currency and status differences.

## Not included
No bank/MFS API key, client secret, password, certificate, private endpoint, account
data or production credential is embedded. Public institution metadata does not
establish API access. Nagorikpay is a third-party gateway; its sandbox is not a
bank API or proof of direct NPSB/BEFTN participation.

## Adapter onboarding gate
For each institution, obtain through its official relationship/technical channel:
1. Signed agreement, data-processing authority and approved use cases.
2. Current OpenAPI/WSDL or message specification, version and change policy.
3. Official sandbox URL, test credentials, mTLS certificate chain and IP allowlist.
4. Authentication, signing, nonce/timestamp, webhook signature and replay rules.
5. Idempotency semantics, status lifecycle, reversal/refund rules.
6. Statement/settlement file format, timezone, cut-off, fees and reference mapping.
7. Rate limits, retry rules, error catalogue, support escalation and SLA.
8. Written UAT sign-off, security test evidence and production approval.

Inject credentials at runtime from the institution-approved secret manager/KMS.
Never commit secrets to Git, CI logs, fixtures or environment files.

## Reconciliation policy
The included engine is read-only. It compares immutable ledger and statement
snapshots by transaction ID, exact decimal amount, currency, status and optional
reference. Duplicates, missing records and mismatches are exceptions requiring
human review. It does not create journal entries, settle funds, reverse payments
or automatically clear exceptions.

Production reconciliation must additionally define business date/timezone,
cut-off windows, fees/taxes, reversals, partial settlements, chargebacks, batch
control totals, opening/closing balances, FX rules and maker-checker approval.
A zero-difference test fixture is not live settlement certification.

## Public source references
- Bangladesh Bank scheduled-bank statistics, April-June 2026:
  https://www.bb.org.bd/pub/quaterly/schbanksta/qtr_schbanksta_sep2026_tpge85.pdf
- Bangladesh Bank payment systems and MFS provider list:
  https://www.bb.org.bd/en/index.php/financialsystems/paysystems
- Bangladesh Bank ICT Security Guideline, API management:
  https://www.bb.org.bd/aboutus/regulationguideline/brpd/jun192023_ictsecurityv4.pdf
- Public third-party Nagorikpay developer documentation:
  https://nagorikpay.com/developers/docs
