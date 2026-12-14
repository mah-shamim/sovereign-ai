# RED TEAM: Module Workflow Gap Audit

**Audit base:** `fix/system-admin-navigation-strict-authz`  
**Scope:** Frontend module routing, backend route coverage, permission boundaries, tenant scoping, and safe implementation order.  
**Status:** Inventory completed; workflow implementation and runtime verification remain open.

## Security invariants

1. `platform_admin` receives navigation visibility only. It must not receive synthetic `*` permissions.
2. Every API operation must enforce its declared permission server-side.
3. Every tenant-owned read, update, and delete must constrain the query by the authenticated tenant.
4. Object-level ACLs remain additional checks where implemented (notably document access).
5. Approval/review endpoints must remain distinct from ordinary create/update operations.
6. Destructive actions must preserve domain semantics (deactivate, dismiss, close, revoke) rather than hard-delete financial evidence.
7. UI visibility is not evidence that a workflow is implemented or that the user is authorized to execute it.

## Module inventory

| UI module | Verified backend surface | Current evidence / gap |
|---|---|---|
| Dashboard | Existing `DemoDashboard` component; it calls tenant-scoped domain APIs | Demo-labelled dashboard exists. Verify displayed records are synthetic and API failures are visible. |
| Data Collection | `GET /data-collection/summary`; `POST /data-collection/imports/{data_type}` | Import and summary APIs exist. Existing `DataCollection.vue` exposes account, transaction, compliance, support, risk, fraud and import sections; audit each form against its exact schema before changes. |
| Banking & Accounts | `POST/GET /banking/accounts`; `PATCH/DELETE /banking/accounts/{account_id}`; transaction create/list; statement ingest/list | Account lifecycle and transaction/statement ingestion/list APIs exist. Transaction update/delete is not present in the audited router. |
| Transactions | `POST/GET /banking/transactions` | Create/list exists. No transaction update/delete route in the audited router; financial transaction mutation must not be invented as generic CRUD. |
| Document Intelligence | Upload, list/detail, jobs, ACL grant/revoke, quarantine list/review/legal hold | Backend surface exists. UI needs dedicated upload/list/job/ACL/quarantine workflows and explicit permissions; quarantine bytes are not downloadable. |
| Private RAG / Knowledge Base | `POST /knowledge/search`; `POST /ai/ask`; prompt list/create | Search and grounded ask APIs exist. Knowledge-source ingestion/lifecycle UI must not be fabricated until supported ingestion API/job contract is confirmed. |
| AML / KYC & Compliance | Compliance case create/list/patch/put/dismiss | Tenant-scoped case lifecycle exists. UI must use schema-supported fields and preserve audit semantics. |
| Sanctions Screening | `GET /sources`; `POST /screen` | Source listing and screening exist. No source-management or screening-case CRUD found in this router; do not imply list maintenance or case adjudication is supported. |
| Risk Management | Assessment create/list/detail; `POST /risk/assessments/{assessment_id}/review` | Review is a distinct endpoint with `risk.review`; unvalidated scores must remain visibly non-authoritative. |
| Fraud Investigation | Case create/list/detail/patch/put/close | Investigation lifecycle exists. Case closure is not evidence of a fraud finding; preserve synthetic/demo labels and human review. |
| Loans & Credit | No loan route verified in the audited router set | Navigation-only until a dedicated router, schemas, permissions, tenant predicates and tests are verified. |
| Letters of Credit (LC) | No trade/LC route verified in the audited router set | Navigation-only until a dedicated router, schemas, permissions, tenant predicates and tests are verified. |

## Verified authorization and tenant-scoping observations

- Domain endpoints declare operation-specific permissions such as `banking.read/write`, `compliance.read/write`, `risk.read/write/review`, and `fraud.cases.read/write`.
- Audited domain SQL for accounts, transactions, statements, compliance, support, risk and fraud applies tenant predicates to relevant record operations.
- Document APIs use `documents.*` permissions and additionally check tenant ownership/document ACL for document visibility and access grants.
- Sanctions endpoints use separate `sanctions.sources.read` and `sanctions.screen` permissions.
- Data import and summary endpoints use `banking.write` and `banking.read` respectively.
- Frontend components must receive the actual `/me` permission set. Do not add wildcard grants for System Admin.

## Priority implementation plan

### P0 — Security regression gate
- Keep PR #153 strict authorization changes as the base; do not merge them implicitly.
- Add negative tests for protected module endpoints: missing permission => 403; wrong tenant/object => denied/not found; valid permission + correct tenant => expected result.
- Confirm `require_roles` has no implicit `platform_admin` bypass.
- Add a frontend regression test proving System Admin sees registered navigation items while the permission array remains unchanged.

### P1 — Finish workflows backed by existing APIs
1. Complete Data Collection forms/lists/import history against actual request/response schemas.
2. Add dedicated Banking/Transactions views; expose only supported read/create/ingest operations.
3. Add Document Intelligence upload, processing status, document list/detail, ACL and quarantine review screens.
4. Add sanctions source visibility and screening workflow, without unsupported source editing.
5. Add risk/fraud review controls only where backend actions exist.
6. Complete Compliance case and Support ticket lifecycle views using separate read/write permissions.

### P2 — Backend coverage gaps
- Design loan/credit endpoints only after defining lifecycle states, approval boundaries, permission keys, audit events, tenant constraints and tests.
- Design LC endpoints only after defining issuance/amendment/documentary-check/approval lifecycle and maker-checker separation.
- Add knowledge-base ingestion only after identifying canonical source-ingestion and job APIs; do not treat chat/search as ingestion.

### P3 — Release verification
- Frontend production build and backend test suite pass.
- API permission matrix passes for each module and role.
- Cross-tenant object access is denied for get/update/delete/review routes.
- CRUD UI actions are verified against live local API responses, not only mocked data.
- Browser smoke test covers all registered modules and reports unavailable workflows honestly.
- Preserve database volumes during rebuilds; never use `docker compose down -v` for this audit.

## Evidence limitations

This is a source-level inventory of the named router/component files on the audit base branch. It does not prove every route is registered in the running container, every request schema is represented correctly in the UI, or end-to-end workflows pass. Loans and LC are explicitly unverified rather than assumed to exist. Runtime/build/test verification must be performed in the local Docker environment after implementation.
