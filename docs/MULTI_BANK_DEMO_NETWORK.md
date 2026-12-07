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
4. Verify HMAC/signature, timestamp skew and replay/idempotency key before accepting an event.
   Production integrations must use institution-approved mTLS and asymmetric signing/key rotation.
5. Validate schemas and enforce payload size, rate limits, timeouts, bounded retries and a dead-letter
   path. Retry only idempotent operations.
6. Preserve source bank reference, event ID, ingestion time and hash for reconciliation/audit.
7. Treat upstream data as untrusted. Sanctions/AML matches remain human-review candidates.
8. No payment, transfer, account mutation, loan approval/disbursement, LC issuance, freeze or block
   action is enabled in this demo.

## External Banker API contract (mock v1)

Each mock bank should implement these read-only endpoints:

- `GET /api/v1/health`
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

The demo Compose overlay now defines five separate internal services for banks 06–10:
`banker-mock-01` through `banker-mock-05`. They share the application image but run as separate
processes with a distinct bank ID and independently generated 256-bit HMAC key. No host ports
are published. The PowerShell and POSIX demo launchers append missing per-bank keys to the local
`.env.demo` file without printing them; existing keys are preserved.

Each service exposes a health endpoint and the read-only contract above. All data is generated
deterministically and carries `SYNTHETIC_DEMO_ONLY`. Requests other than health must include
`X-Demo-Timestamp` and `X-Demo-Signature`; signatures cover timestamp, HTTP method, path and
query string, and timestamps outside a 60-second window are rejected. The service rejects
non-GET requests, limits page sizes and prevents reading another bank's statement/event by
reference prefix. A small client signer and tests cover valid/invalid signatures and read-only
behavior.

This implements isolated mock upstream services and their request-signing primitive. It does
**not** yet implement a scheduled ingestion worker, a production Banker API connector, mTLS,
secret-manager delivery, or durable cross-bank PostgreSQL portfolio seeding. Do not describe the
five mock services as live-bank integrations.


### Demo signing-key defaults

The five `BANKER_06_HMAC_KEY` through `BANKER_10_HMAC_KEY` entries in `.env.example` are fixed synthetic placeholders used only so CI can parse the optional demo Compose overlay. They are public test values and must never be reused outside this synthetic, read-only demo. The `demo.sh` and `demo.ps1` launchers instead generate distinct cryptographically random 256-bit keys in the local `.env.demo` file and preserve existing local keys. The launchers pin API and web images to `sha-f15f09ac4119`, published after the mock service merge.
