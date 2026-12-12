# Data Collection and Ingestion

## Scope

The first delivery provides authenticated manual account and transaction entry, plus tenant-scoped CSV/XLSX import for those two record types. Existing authenticated APIs remain the manual-entry path for compliance cases, support tickets, risk assessments and fraud cases. Additional UI forms and provider-specific CBS adapters are separate follow-up work.

## User workflow

1. Sign in with an account granted `banking.read` to open Data Collection.
2. Create an account or transaction using the form, or select a CSV/XLSX file.
3. Imports are limited to 5 MiB and 5,000 data rows. XLSX uses the first worksheet.
4. The importer validates required columns, field formats, account references, currency, positive decimal amounts and timezone-aware timestamps.
5. Duplicate tenant-scoped external references are skipped. Invalid rows are skipped and up to 100 row-level errors are returned.
6. Import job totals and source metadata are stored in `data_import_jobs`; an audit event records the import summary.
7. Dashboard totals are read from tenant-scoped database COUNT queries, not the first page of list API results.

## CSV templates

Accounts:
```csv
external_ref,account_type,currency
ACC-10001,savings,BDT
```

Transactions (the `account_ref` is the account's external_ref):
```csv
external_ref,account_ref,amount,currency,direction,occurred_at,channel,counterparty_ref
TXN-10001,ACC-10001,12500.00,BDT,credit,2026-12-13T10:00:00Z,branch,CP-100
```

## API

- `GET /api/v1/data-collection/summary` — tenant database totals and recent import jobs.
- `POST /api/v1/data-collection/imports/accounts` — multipart field `file`.
- `POST /api/v1/data-collection/imports/transactions` — multipart field `file`.
- Existing manual endpoints: `POST /api/v1/banking/accounts` and `POST /api/v1/banking/transactions`.

Import currently requires `banking.write`; summary requires `banking.read`. The database enforces tenant RLS. No live banking provider is activated by this feature.

## Production boundary

This is a controlled first increment, not a production CBS connector. Provider integrations require institution-approved sandbox contracts, mTLS/OAuth, secret-manager references, signed webhooks where applicable, idempotency, reconciliation, data residency/retention approval and explicit change authorization. Do not import real customer data into the synthetic demo tenant. Keep demo records classified as synthetic.
