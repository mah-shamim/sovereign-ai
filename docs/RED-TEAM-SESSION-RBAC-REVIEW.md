# RED TEAM: Session Lifecycle, API Authorization & Core Navigation

## Scope delivered in this branch

- Browser sign-in now uses `POST /api/v1/auth/session/login`; the refresh credential is returned only as an HttpOnly cookie, not in browser-readable JSON.
- Browser session restoration uses `POST /api/v1/auth/session/refresh`. Refresh credentials are rotated and stored as hashes server-side.
- Browser logout uses `POST /api/v1/auth/session/logout`; it revokes the session by the cookie even if the short-lived access token has expired, then clears the cookie.
- Refresh-token replay history is tenant-scoped and RLS-protected. Reuse of a consumed token revokes the associated session family and writes an audit event.
- `POST /api/v1/auth/password/change` requires the current password, requires a 16-character minimum new password, rejects reusing the current password, revokes all sessions and records an audit event.
- Frontend keeps only the short-lived access token in Nuxt memory. It restores the session after page refresh via the HttpOnly cookie and serializes concurrent refresh requests.
- The navigation displays the 11 confirmed core modules only when the current user has the mapped permission. Administration navigation is gated by `users.manage`.
- Users & Roles has an explicit role-edit dialog, account enable/disable and one-time admin password reset. Email editing is deliberately absent because no verified email-change API exists.

## Permission map used by the menu

| Menu | Required permission |
|---|---|
| Dashboard | `admin.overview.read` |
| Banking & Accounts | `banking.read` |
| Transactions | `banking.read` |
| Document Intelligence | `documents.read` |
| Private RAG / Knowledge Base | `ai.chat` |
| AML / KYC & Compliance | `compliance.read` |
| Sanctions Screening | `sanctions.screen` |
| Risk Management | `risk.read` |
| Fraud Investigation | `fraud.cases.read` |
| Loans & Credit | `lending.read` |
| Letters of Credit (LC) | `trade.read` |

The UI visibility check is a convenience only. Backend `current_user` and `require_permissions` remain authoritative. Each module's full workflow must use its own backend endpoints and permission dependencies.

## Security observations and remaining controls

1. The legacy machine/API endpoints `/auth/login` and `/auth/refresh` remain available for existing non-browser clients and still return token JSON. Browser code must use only the new `/auth/session/*` routes.
2. Browser refresh cookie is HttpOnly, SameSite=Lax, scoped to `/api/v1/auth/session`, and Secure in production. Deployment must keep frontend and API same-site for this cookie policy, or explicitly design a stricter CSRF-protected cross-site deployment.
3. CORS must list only trusted frontend origins. The browser session routes additionally validate an Origin header when one is present.
4. Access tokens remain short-lived bearer tokens in memory; do not move them or refresh credentials into localStorage/sessionStorage.
5. Role changes, account deactivation and password resets must continue to revoke sessions. Verify these actions against a running database before production.
6. The 11 menu entries are navigation scaffolding, not a claim that every listed module has a complete user-facing workflow. In particular Audit & Security and Settings currently remain administrative navigation placeholders pending dedicated APIs/screens.
7. Production readiness still requires external deployment validation: HTTPS, exact CORS origins, cookie domain/path behavior, reverse-proxy headers, database migration execution, backup/restore and independent security review.

## Verification checklist

- Unit tests: browser cookie flags, allowed/untrusted Origin, password policy.
- E2E tests: sign-in screen, session restoration, role-filtered menus and logout.
- API integration tests still required against PostgreSQL: login → refresh → refresh replay → session revocation; password change → all sessions invalid; cross-tenant access denied; role escalation denied; disabled user rejected.
- Do not treat CI success alone as proof of production security. Run the integration checklist against a clean demo database and review audit rows.
