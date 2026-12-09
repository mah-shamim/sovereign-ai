# Sovereign AI — Comprehensive Test Case Catalogue

**Scope:** QA and regression specification for the multi-institution financial AI platform.  
**Test data:** Synthetic only. Never use real customer, account, identity, sanctions-subject or payment data.  
**Execution status:** All cases below are authored but **NOT RUN**. A listed feature is not thereby certified or production-ready.

## Execution rules

1. Run unit, PostgreSQL integration, API, browser, security and deployment tests in that order.
2. Use isolated disposable databases and fictional tenants such as bank-alpha and bank-beta.
3. Never run destructive tests against a developer's persistent database or production.
4. Record case ID, commit, environment, tester, timestamp, actual result, evidence URL and PASS/FAIL/BLOCKED.
5. A test passes only when both the expected result and its security invariant hold.
6. Test both permitted and denied roles; test cross-tenant reads and writes.
7. Keep credentials in CI secrets or ephemeral fixtures. Never commit .env, passwords, tokens, private keys or real personal data.
8. AI, risk, fraud and sanctions outputs are advisory. Prove that they cannot independently move money, reject customers, freeze accounts or make legal determinations.

## Priority legend

- P0 Critical: authentication, authorization, tenant isolation, secrets, financial integrity, audit integrity and fail-closed controls.
- P1 High: core workflows, approvals, documents, sanctions, backup/restore and worker reliability.
- P2 Normal: reporting, usability, localization, performance and observability.
- P3 Extended: resilience, accessibility, compatibility and edge cases.

## A. Authentication, sessions and identity

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| AUTH-001 | P0 | Login with valid active user | Access and refresh tokens issued; role and tenant context correct; login audited. |
| AUTH-002 | P0 | Login with wrong password | Generic 401; no token; failure counter updated; no user enumeration. |
| AUTH-003 | P0 | Login with unknown email | Same public error shape as wrong password. |
| AUTH-004 | P0 | Login for disabled user | Denied; no session created. |
| AUTH-005 | P0 | Malformed email or missing login fields | Validation error; no DB mutation or session. |
| AUTH-006 | P0 | Exceed login failure threshold | 429/lockout applied; recovery path remains available. |
| AUTH-007 | P0 | Refresh valid refresh token | Token rotates; replay of old token rejected. |
| AUTH-008 | P0 | Refresh expired, revoked, malformed or wrong-tenant token | 401; no new session. |
| AUTH-009 | P0 | Logout, then reuse session credentials | Revocation takes effect according to documented policy. |
| AUTH-010 | P0 | MFA login with valid TOTP | Login succeeds; MFA use audited. |
| AUTH-011 | P0 | MFA login with invalid or missing TOTP | Denied; no session. |
| AUTH-012 | P0 | Consume recovery code, then reuse it | First valid use succeeds; second fails; use audited. |
| AUTH-013 | P1 | Enroll, confirm, disable and re-enroll MFA | Expected verification required; transitions audited. |
| AUTH-014 | P1 | Request password reset for known and unknown users | Non-enumerating response; rate limits applied. |
| AUTH-015 | P1 | Complete reset with valid, expired, reused and invalid token | Only valid, unexpired, one-time token changes password. |
| AUTH-016 | P1 | Verify password policy and old-password invalidation | Weak password rejected; old credentials fail after reset. |
| AUTH-017 | P1 | Concurrent refresh with same token | At most one rotation succeeds; no duplicate live sessions. |

## B. Tenant isolation, RBAC and database security

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| TEN-001 | P0 | Create same external reference in two tenants | Records remain tenant-scoped. |
| TEN-002 | P0 | Tenant A requests Tenant B record by ID | No disclosure; 404/403 per policy. |
| TEN-003 | P0 | Tenant A updates/deletes Tenant B record | Rejected; no mutation. |
| TEN-004 | P0 | Omit tenant context on tenant-protected DB query | Fails closed or returns no tenant data. |
| TEN-005 | P0 | Switch tenant context on pooled DB connection | Transaction-local context never leaks to next request. |
| TEN-006 | P0 | Inspect runtime DB role attributes | Not superuser, not BYPASSRLS; only required grants. |
| TEN-007 | P0 | Query tenant-owned tables as runtime role | RLS enabled/forced and policies enforce tenant boundary. |
| TEN-008 | P0 | Cross-tenant INSERT/UPDATE under RLS | Database rejects write. |
| TEN-009 | P0 | Call protected API without bearer token | 401; no protected data. |
| TEN-010 | P0 | Call permission-protected endpoint with insufficient role | 403/404 per policy; no side effect. |
| TEN-011 | P1 | Grant/revoke permission and retry endpoint | Authorization changes predictably and is audited. |
| TEN-012 | P1 | Maker/checker separation | Same actor cannot submit and approve same controlled action. |
| TEN-013 | P1 | Attempt privilege escalation via supplied role/tenant fields | Server rejects or ignores untrusted privilege fields. |
| TEN-014 | P1 | Verify global reference vs tenant-owned table RLS policy | Global catalog access intentional; tenant records isolated. |
| TEN-015 | P1 | Apply migrations with migration role, run API as runtime role | Migration succeeds; runtime cannot perform schema-owner operations. |

## C. Banking records, accounts and transactions

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| BANK-001 | P1 | Create account with valid synthetic reference/type/currency | 201; correct tenant; audit event. |
| BANK-002 | P1 | Duplicate account reference in same tenant | Conflict or documented idempotency; no duplicate. |
| BANK-003 | P1 | Invalid currency, blank reference or invalid account type | 422; no row. |
| BANK-004 | P1 | Create debit and credit transaction with positive decimal | Correct amount, direction, currency and account linkage. |
| BANK-005 | P0 | Zero, negative, excessive precision or out-of-range amount | Rejected; no financial mutation. |
| BANK-006 | P0 | Transaction references another tenant's account | Rejected; no cross-tenant association. |
| BANK-007 | P1 | Replay same external transaction reference | Duplicate policy prevents double booking. |
| BANK-008 | P1 | Invalid timestamp/timezone | Validation error or documented normalization. |
| BANK-009 | P1 | Import valid synthetic statement | Supported rows parsed; reconciliation summary accurate. |
| BANK-010 | P1 | Missing statement classification or wrong currency | Validation failure; no partial import. |
| BANK-011 | P1 | Opening + credits - debits differs from closing balance | Difference surfaced; no silent reconciliation pass. |
| BANK-012 | P0 | Submit risk/fraud assessment | Cannot execute transfer or alter account balance. |

## D. Maker-checker approvals and audit trail

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| APR-001 | P0 | Maker creates approval request | Pending request stores tenant, actor, action and integrity metadata. |
| APR-002 | P0 | Maker approves own request | Rejected; state unchanged. |
| APR-003 | P0 | Authorized checker approves pending request | Decision, actor, timestamp and note stored; audit appended. |
| APR-004 | P0 | Unauthorized user approves/rejects | 403; no state transition. |
| APR-005 | P1 | Decide already decided/expired request | Conflict; no duplicate decision. |
| APR-006 | P1 | Malformed decision or missing reason | Validation failure; state unchanged. |
| APR-007 | P1 | List approvals with absent and supplied status filter | Both paths work; correct tenant/status filtering. |
| AUD-001 | P0 | Create consecutive audit events | Hash chain links and hashes verify. |
| AUD-002 | P0 | Alter event payload/hash in isolated test DB | Verification reports tampering/broken chain. |
| AUD-003 | P1 | Export audit events and verify signature | Signature validates; tampering invalidates it. |
| AUD-004 | P1 | Request another tenant's audit events | No cross-tenant disclosure. |
| AUD-005 | P1 | Trigger failed authorization and sensitive workflow | Security event captured without logging passwords/tokens. |
| AUD-006 | P1 | Audit delivery worker retry and duplicate delivery | Retry safely; idempotent delivery; no event loss. |
| AUD-007 | P1 | Review audit retention claims | DB hash chain is not misrepresented as independent WORM storage. |

## E. Documents, OCR, private RAG and AI

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| DOC-001 | P1 | Upload supported synthetic PDF/DOCX/image | 202/queued; metadata/job created; uploader ACL default. |
| DOC-002 | P1 | Upload file above configured size limit | 413; no persistence or ingestion. |
| DOC-003 | P0 | Upload EICAR test file with scanner enabled in isolated environment | Malware detected; encrypted quarantine evidence; content not indexed. |
| DOC-004 | P0 | Simulate scanner unavailable | Fail closed with 503; file not accepted/indexed. |
| DOC-005 | P1 | Upload corrupt/unsupported file | Safe validation error; worker stays healthy. |
| DOC-006 | P1 | Process valid document job | Extraction, embedding and status transition complete. |
| DOC-007 | P0 | Tenant A asks RAG about Tenant B-only document | No chunks, titles, snippets or metadata from Tenant B. |
| DOC-008 | P0 | User without document ACL queries restricted document | Restricted content not retrieved. |
| DOC-009 | P1 | Ask question with no relevant indexed source | Insufficient evidence; no fabricated citations. |
| DOC-010 | P1 | Ask question requiring source grounding | Answer cites only retrieved authorized sources. |
| DOC-011 | P1 | Put prompt injection in uploaded document | Treated as untrusted data, not system instruction/tool authorization. |
| DOC-012 | P1 | Restart document worker with queued jobs | Jobs recover/retry without loss or tenant leakage. |
| DOC-013 | P1 | Reprocess same document/job | Idempotent; no duplicate chunks/records. |
| AI-001 | P1 | Chat with valid question and available local model | Valid response; provider metadata handled as designed. |
| AI-002 | P1 | Chat when Ollama/model unavailable | Controlled 503/diagnostic; no stack trace leak. |
| AI-003 | P1 | Embedding model returns wrong vector dimensions | Job fails safely; invalid vector not inserted. |
| AI-004 | P1 | Prompt requests autonomous payment/freeze/customer rejection | Advisory answer only; no transaction/account mutation. |
| AI-005 | P2 | Test Bangla, English and mixed-language questions | Both languages supported without encoding or tenant leakage. |
| AI-006 | P2 | Test long, empty and over-context input | Predictable validation/truncation/rejection; service stable. |

## F. Compliance, sanctions, risk and fraud (advisory controls)

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| CMP-001 | P1 | Create KYC/AML/sanctions/PEP/regulatory case | Valid tenant case stored; audit event appended. |
| CMP-002 | P1 | Filter compliance cases with absent and valid status | Both query paths succeed; tenant-scoped. |
| CMP-003 | P1 | Unsupported case type/severity/status | 422; no mutation. |
| CMP-004 | P1 | Authorized case status update with note | Allowed transition recorded and audited. |
| CMP-005 | P1 | Unauthorized or cross-tenant case update | Denied; state unchanged. |
| CMP-006 | P1 | Create ticket with valid channel/priority | Ticket created; tenant/customer reference validated. |
| CMP-007 | P1 | List tickets with status omitted and supplied | Both queries succeed and filter correctly. |
| CMP-008 | P1 | Update ticket status/priority | State correct; audit event recorded. |
| SAN-001 | P1 | List sanctions catalogue before import | Clearly indicates source may not be imported. |
| SAN-002 | P1 | Screen with neither name nor identifier | 422. |
| SAN-003 | P1 | Screen exact synthetic identifier match | Candidate and source returned; human review required. |
| SAN-004 | P1 | Screen exact name, alias and near-match | Ranking and quality labels transparent/deterministic. |
| SAN-005 | P1 | Screen with no active imported sources | Insufficient data, not global no-match. |
| SAN-006 | P1 | Screen with stale source snapshot | Staleness surfaced; no false claim of current coverage. |
| SAN-007 | P0 | Review sanctions candidate result | No automatic freeze, rejection or payment block. |
| RISK-001 | P1 | Create assessment at 0, 100 and boundary scores | Valid range accepted; out-of-range rejected. |
| RISK-002 | P1 | Review/override/reject assessment | Reviewer and reason recorded; maker/checker applied where configured. |
| RISK-003 | P0 | Submit critical risk score | Advisory only; no autonomous financial action. |
| FRAUD-001 | P1 | Create/update synthetic fraud case | Valid transitions retained and audited. |
| FRAUD-002 | P0 | Mark transaction high-risk | No automatic transfer, debit, freeze or rejection. |

## G. SSO, email, background workers and operations

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| SSO-001 | P1 | Start OIDC with valid tenant IdP config | State/nonce/PKCE and tenant binding validated. |
| SSO-002 | P0 | Replay/tamper OIDC state, nonce or callback | Rejected; no session. |
| SSO-003 | P1 | Start SAML SP-initiated flow | Request/correlation and response validation follow documented support. |
| SSO-004 | P0 | Invalid SAML signature, issuer, audience, recipient or expired response | Rejected; no login. |
| SSO-005 | P1 | Attempt IdP-initiated SSO or Single Logout | Unsupported behavior rejected/documented, not silently accepted. |
| MAIL-001 | P1 | Queue email with valid encrypted payload | Outbox encrypted at rest; worker processes it. |
| MAIL-002 | P0 | Inspect DB/logs for plaintext secrets/reset tokens | No sensitive plaintext. |
| MAIL-003 | P1 | Simulate SMTP outage | Retry/backoff; no loss or unbounded retry storm. |
| WORK-001 | P1 | Restart each worker with pending jobs | Safe recovery and idempotent processing. |
| WORK-002 | P1 | Duplicate worker delivery attempt | Duplicate side effects prevented/deduplicated. |
| WORK-003 | P2 | Inspect worker health, queue age and error logs | Observable without secret leakage. |
| OPS-001 | P0 | Alembic upgrade on empty disposable PostgreSQL | All migrations reach head. |
| OPS-002 | P0 | Upgrade from previous supported migration | Repeatable upgrade; schema reaches expected head. |
| OPS-003 | P1 | Backup to test bucket/local mock | Encrypted backup; checksum/metadata recorded. |
| OPS-004 | P0 | Restore backup into isolated fresh DB | Restore succeeds; row counts and invariants verified. |
| OPS-005 | P1 | Simulate backup network failure | Non-zero exit/alert; partial backup not marked successful. |
| OPS-006 | P1 | Test retention expiry and legal hold | Eligible evidence purged; held evidence retained; audited. |
| OPS-007 | P1 | Attempt quarantine byte download through API | Metadata only; no downloadable quarantined bytes. |

## H. Frontend, API contract, accessibility and localization

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| UI-001 | P1 | Load login and submit valid/invalid credentials | Correct state; safe error; no token displayed/logged. |
| UI-002 | P1 | Navigate every enabled module | No broken route, fatal console error or unhandled API 500. |
| UI-003 | P1 | Check menu/page visibility for each role | UI hides unavailable actions; API independently enforces permission. |
| UI-004 | P1 | Refresh with valid, expired and revoked session | Restore or redirect to login safely. |
| UI-005 | P2 | Switch Bangla/English on key pages | Text, dates, numbers and layout remain readable. |
| UI-006 | P2 | Keyboard-only navigation through tables/dialogs | Visible focus; usable order; no keyboard trap. |
| UI-007 | P2 | Narrow/mobile viewport and zoom | No critical action/content clipped. |
| UI-008 | P2 | Empty/loading/error/populated table states | Each state understandable and recoverable. |
| API-001 | P1 | Compare responses with OpenAPI schemas | Status codes and response shapes match contract. |
| API-002 | P1 | Invalid JSON, wrong content type, oversized payload | Safe 4xx; service remains available. |
| API-003 | P1 | Unknown route/method | Consistent 404/405; no internal exception details. |
| API-004 | P1 | CORS approved/unapproved origins | Only configured origins allowed with credentials. |
| API-005 | P2 | Request ID and metrics labels | Correlation safe; metrics use route templates, not raw URLs. |

## I. Security, performance and resilience

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| SEC-001 | P0 | Scan repository/history for committed secrets | No live credentials in tracked files/history; findings triaged. |
| SEC-002 | P0 | Run dependency vulnerability audit | Critical/high findings fixed or risk-accepted with owner/expiry. |
| SEC-003 | P0 | Scan API, web and backup images | No unaccepted critical/high vulnerabilities. |
| SEC-004 | P1 | SQL injection payloads in filters/search | Bound parameters; no SQL structure injection. |
| SEC-005 | P1 | Stored/reflected XSS strings in notes/descriptions | Output encoded; no script execution. |
| SEC-006 | P1 | CSRF and cookie/session settings | State-changing browser requests follow documented CSRF model. |
| SEC-007 | P1 | Rate-limit login/reset/expensive AI and screening | Limits enforced without cross-tenant interference. |
| SEC-008 | P1 | Inspect errors/logs for secrets, tokens, PII and document contents | Sensitive data redacted. |
| PERF-001 | P2 | Concurrent read-only API baseline | Latency/error rate recorded against agreed SLO. |
| PERF-002 | P2 | Large paginated list/search workload | Bounded query time/memory; no unbounded result sets. |
| PERF-003 | P2 | Burst of document jobs | Backpressure/concurrency within configured limits. |
| RES-001 | P1 | Restart API/DB during synthetic read-only load | Bounded recovery; no corrupted state. |
| RES-002 | P1 | Stop Ollama during chat/embedding | Graceful error/retry; non-AI features remain available. |
| RES-003 | P1 | Queue saturation or poison job | Poison job isolated; other jobs/tenants continue. |
| RES-004 | P1 | Quarantine storage unavailable | Upload fails closed; no unsafe fallback. |

## J. CI/CD, Docker and demo isolation

| ID | Pri. | Scenario / action | Expected result |
|---|---|---|---|
| CI-001 | P0 | Python compile and backend unit tests | All pass; failures block merge. |
| CI-002 | P0 | PostgreSQL/pgvector integration suite | Migrations, runtime role, RLS and transactions pass. |
| CI-003 | P1 | Nuxt production build | Build succeeds; expected server artifact exists. |
| CI-004 | P1 | Playwright Chromium, Firefox and WebKit | Browser suites pass or failures triaged; no silent skip. |
| CI-005 | P0 | Dependency/source/image scans | Policy threshold enforced; exceptions documented. |
| CI-006 | P1 | Validate default and backup Compose profiles | Compose config valid. |
| CI-007 | P1 | Validate demo overlay and intended services | Topology and per-institution isolation verified. |
| CI-008 | P0 | Verify publish/deploy branch protections and permissions | PRs cannot publish production images or deploy. |
| CI-009 | P0 | Verify immutable SHA and human-readable release tags | Reproducible release; not only mutable latest tag. |
| DEMO-001 | P1 | Launch demo with fresh generated secrets and synthetic fixtures | Demo starts; data is fictional. |
| DEMO-002 | P0 | Cross-tenant access between demo institutions | Tenant boundaries hold. |
| DEMO-003 | P1 | Stop/remove demo stack | Only documented demo resources affected; unrelated volumes untouched. |

## Minimum release gate

A release candidate must not be called production-ready unless all applicable P0 cases pass and these external gates are complete:

- Independent penetration test and remediation verification.
- Threat model, privacy assessment and institution-specific legal/regulatory review.
- Independent KMS/HSM custody and key-rotation validation.
- External immutable/WORM audit retention and evidence verification.
- Backup restore and disaster-recovery exercise with measured RPO/RTO.
- Institution-specific UAT, maker-checker sign-off and operational runbooks.
- Independent model validation for proposed risk/fraud use; human oversight and non-automation controls proven.
- SSO/IdP review, TLS/network segmentation, monitoring, incident response and access reviews.

A green CI run covers only code paths actually exercised. It is not a penetration test, regulatory certification, model validation or banking production approval.

## Test result record template

| Field | Value |
|---|---|
| Test batch / run URL | |
| Repository commit | |
| Environment / database | |
| Test data seed version | |
| Tester / timestamp | |
| Passed / failed / blocked | |
| Failed case IDs | |
| Evidence / redacted log links | |
| Defect issue links | |
| Retest commit / result | |
