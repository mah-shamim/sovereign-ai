# Ten-bank synthetic demo network

## Scope

This adds **ten additional fictional institutions** alongside Sovereign Demo Bank. It is a
demo topology and integration contract, not a claim that ten new production-ready bank tenants
have already been provisioned in the live application database.

- Banks 01–05 share the Sovereign AI API process and API base URL.
- Banks 06–10 connect through five separate, Docker-internal **mock Banker API** services.
- Every bank has a unique tenant ID. Shared API does not mean shared tenant data.
- All records must carry `SYNTHETIC_DEMO_ONLY`; financial write operations remain disabled.

The machine-readable source of truth is [`config/demo_banks.json`](../config/demo_banks.json).
Validate it with:

```bash
python tools/validate_demo_bank_network.py
```

## Institution roster

| ID | Fictional institution | Integration |
|---|---|---|
| bank-01 | Aster National Demo Bank | Shared Sovereign API |
| bank-02 | BlueRiver Demo Bank | Shared Sovereign API |
| bank-03 | Cedar Finance Demo Bank | Shared Sovereign API |
| bank-04 | Delta Union Demo Bank | Shared Sovereign API |
| bank-05 | Evergreen Trust Demo Bank | Shared Sovereign API |
| bank-06 | Fjord Digital Demo Bank | External mock Banker API |
| bank-07 | Granite Commercial Demo Bank | External mock Banker API |
| bank-08 | Harbor Mutual Demo Bank | External mock Banker API |
| bank-09 | Indigo Islamic Demo Bank | External mock Banker API |
| bank-10 | Juniper Cooperative Demo Bank | External mock Banker API |

Each bank's seed target is at least 100 synthetic accounts, 200 transactions, 25 compliance
cases, 20 risk assessments, 20 fraud review cases, 15 loan applications and 10 draft/review
letters of credit. These are target counts in the manifest, not evidence of database rows already
created. The existing Sovereign Demo Bank seed remains a separate institution.

## Topology

```mermaid
flowchart TB
  UI[Demo UI / operator]
  API[Sovereign AI API]
  subgraph Shared[Five banks — shared API process]
    B1[Bank 01 tenant]
    B2[Bank 02 tenant]
    B3[Bank 03 tenant]
    B4[Bank 04 tenant]
    B5[Bank 05 tenant]
  end
  subgraph External[Five banks — separate mock Banker APIs]
    M6[Banker mock 06]
    M7[Banker mock 07]
    M8[Banker mock 08]
    M9[Banker mock 09]
    M10[Banker mock 10]
  end
  UI --> API
  B1 --> API
  B2 --> API
  B3 --> API
  B4 --> API
  B5 --> API
  M6 --> API
  M7 --> API
  M8 --> API
  M9 --> API
  M10 --> API
```

The external mock services are separate logical upstreams. A future Compose implementation must
give each one a distinct service name, health check, per-bank service identity and network policy;
they must not be exposed on host interfaces by default.

## Security and isolation contract

1. Resolve tenant identity from authenticated server-side credentials/claims, never from a
   caller-controlled tenant header or request body.
2. Set transaction-local tenant context for every database transaction and rely on FORCE RLS.
3. Use unique service identities and signing keys per external mock bank; never share a demo key.
4. Verify HMAC/signature, timestamp skew, unique nonce and replay protection before accepting a
   request. Production integrations must use institution-approved mTLS and asymmetric signing/key rotation.
5. Validate schemas and enforce payload size, rate limits, timeouts, bounded retries and a dead-letter
   path. Retry only idempotent operations.
6. Preserve source bank reference, event ID, ingestion time and hash for reconciliation/audit.
7. Treat upstream data as untrusted. Sanctions/AML matches remain human-review candidates.
8. No payment, transfer, account mutation, loan approval/disbursement, LC issuance, freeze or block
   action is enabled in this demo.

## External Banker API contract (mock v1)

Each mock bank should implement these read-only endpoints:

- `GET /api/v1/bank/profile`
- `GET /api/v1/accounts?cursor=...`
- `GET /api/v1/transactions?since=...&cursor=...`
- `GET /api/v1/statements/{account_ref}`
- `GET /api/v1/events/{event_id}`

Sovereign AI's adapter boundary should normalize responses into versioned internal DTOs and
persist them only under the configured tenant. Do not assume every real Banker API has these paths:
real institutions require their own signed interface specification and contract tests.

## Acceptance evidence

- Manifest validator passes and rejects wrong counts, duplicate tenant IDs, credentials and enabled
  writes.
- Per-tenant database integration tests prove cross-tenant reads/writes are denied.
- Contract tests exercise each mock service independently, including bad signature, replay,
  malformed payload, timeout, duplicate event and pagination.
- Reconciliation tests prove stable idempotency and report unmatched/duplicate records.
- UI clearly labels all ten institutions as synthetic.

A manifest check alone does not prove database provisioning, RLS enforcement, running services,
or API integration. Do not claim those until corresponding Compose, integration and browser tests
are implemented and pass.

## Shared customers, accounts, loans and letters of credit

The companion config/demo_customer_portfolio.json is a deterministic synthetic relationship graph: 100 stable global synthetic customer IDs; 20 customers with accounts at all ten banks; 50 with accounts at multiple (but not all) banks; and 30 with accounts at one bank only. Each bank membership has a bank-local customer alias and bank-local account references. The global ID is a synthetic correlation key, not a national identifier or account credential.

The fixture contains 40 synthetic loan records and 25 synthetic LC records, each attached only to a bank where that customer has a membership. Loan decisions require human credit committee review; LC issuance is disabled. Run python tools/validate_demo_bank_network.py to validate the topology, membership distribution, record linkage, synthetic markers and safety gates.

**Privacy boundary:** bank users see only their own tenant's customer aliases, accounts, loans and LCs. Cross-bank customer resolution belongs in a separately authorized group-level service with purpose limitation, lawful basis/consent where applicable, auditable access and field minimization. A shared global ID must never bypass tenant RLS or reveal another bank's data. These JSON fixtures are not a substitute for durable tenant-scoped DB seeding or a production identity-resolution service.

## Implemented mock Banker API containers

The demo Compose overlay defines five separate internal services for banks 06–10:
`banker-mock-01` through `banker-mock-05`. They share the application image but run as separate
processes with a distinct bank ID and independently generated 256-bit HMAC key. No host ports
are published. The PowerShell and POSIX demo launchers append missing per-bank keys to the local
`.env.demo` file without printing them; existing keys are preserved.

Each service exposes a health endpoint and the read-only contract above. All data is generated
deterministically and carries `SYNTHETIC_DEMO_ONLY`. Requests other than health must include
`X-Demo-Timestamp`, `X-Demo-Nonce` and `X-Demo-Signature`. The signature covers timestamp,
nonce, HTTP method, path and normalized query string. Timestamps outside a 60-second window,
malformed nonces and previously accepted nonces are rejected. The nonce cache is bounded to
10,000 entries and fails closed when full.

**Demo limitation:** replay detection is process-local and expires after 60 seconds. It protects
a single-process mock demo only; it is not a distributed replay defense. A production connector
must use a shared durable replay store or a vetted mTLS/API gateway with institution-approved
key custody and rotation. No replay-protection claim should be made for multi-worker or
multi-replica deployments based on this in-memory cache.

The mock rejects non-GET requests, limits page sizes and prevents reading another bank's
statement/event by reference prefix. The client signer generates a fresh cryptographic nonce
for each request. These are isolated mock upstreams, not live-bank integrations.


## Durable ten-bank portfolio seeding (PR #104)

The companion PostgreSQL migration `0020_durable_multibank_portfolio` creates tenant-scoped tables for bank-local customer aliases, accounts, loans and draft/review LCs. Every table has FORCE ROW LEVEL SECURITY, tenant-qualified foreign keys, and synthetic-only classification checks. The global synthetic customer correlation key is duplicated only as a value inside each tenant's isolated row; no global lookup table or cross-bank query path is created.

After migrations, the explicit demo-only seeder can create the ten tenant registry rows and idempotently load the fixture:

```bash
cd backend
ENABLE_MULTI_BANK_DEMO_SEED=true python -m app.scripts.seed_multi_bank_portfolio
```

It refuses production, requires explicit opt-in, validates the 100-customer / 20-all-bank / 50-multi-bank / 30-single-bank distribution, and verifies the 40 human-review-only loans and 25 disabled-issuance LCs. It never creates user credentials, uses live bank APIs, or writes financial instructions. Run with the least-privilege application DB role after Alembic upgrade. The seed output reports inserted counts; reruns return zero new rows while preserving the same data.

The new portfolio tables are separate from operational ledger tables until a reviewed bank-specific mapping and reconciliation process exists. This is durable demo data, not a live core-banking integration or production customer identity graph.
