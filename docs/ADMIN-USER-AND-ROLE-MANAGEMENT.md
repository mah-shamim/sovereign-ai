# Institution user and role administration

The authenticated administration API is tenant-scoped. Migration `0030_admin_full_permissions`
grants the wildcard permission (`*`) to the built-in `platform_admin` and
`institution_admin` roles. This lets institution administrators perform all
permission-gated operations within their own tenant, including read, create,
update, delete, review/approve, import/export, and user management wherever the
corresponding endpoint exists. It does not create missing product workflows or
endpoints.

Wildcard permission is evaluated by the backend `require_permissions` guard and
is also returned by `/me` for frontend navigation. Tenant row-level security
and explicit tenant filters remain mandatory. A wildcard does not bypass tenant
isolation, authentication, MFA, session revocation, immutable audit logs, or
maker-checker constraints.

Only the distinct `platform_admin` role can grant or manage elevated
administrator roles. An `institution_admin` with wildcard tenant permissions
does not become a platform administrator.

## Endpoints

All endpoints are under `/api/v1/admin` and require a Bearer access token.

- `GET /roles`: list assignable built-in or tenant roles.
- `GET /users`: list users in the caller's institution.
- `POST /users`: create an active user and assign one or more roles. If `password`
  is omitted, the API generates a strong temporary password and returns it once.
- `PUT /users/{id}/roles`: replace role assignments. Existing sessions are revoked.
- `PATCH /users/{id}/status`: activate or deactivate an account. Deactivation revokes sessions.
- `POST /users/{id}/reset-password`: generate a new one-time temporary password and revoke sessions.

Only a platform administrator may grant the `platform_admin` or
`institution_admin` roles. Institution administrators can assign the analyst and
employee roles. Administrators cannot change their own roles or deactivate their
own account; the last active platform administrator is protected. User creation,
role changes, status changes and password resets are written to the tenant's
append-only audit chain.

The current role catalogue is fixed to the built-in roles:
`platform_admin`, `institution_admin`, `risk_analyst`, `fraud_analyst`,
`compliance_officer`, and `employee`. This release assigns existing roles; it
does not create arbitrary permission bundles or custom role definitions.

## Demo credentials

Run `./demo.sh` (Linux/macOS) or `./demo.ps1` (Windows). The launcher creates
`.env.demo` with independent random passwords for the bootstrap administrator,
Risk Analyst, Fraud Analyst and Compliance Officer. It provisions `BOOTSTRAP_TENANT_ID=sovereign-demo-bank` for new installations and preserves the existing tenant identifier on older local demo installations (including the legacy `demo-bank` tenant), so existing database records are not orphaned. The file is protected with owner-only permissions where supported. The file is local-only and must never be committed.

On the first run with this update, the launcher rotates the bootstrap admin and all three demo analyst passwords once because older local credentials may have been disclosed. The new values are retained in `.env.demo`. The demo seed synchronizes the three analyst passwords from that file on each seed run, and `migrate_demo_emails` synchronizes the admin password, so the configured credentials and database hashes do not silently drift.
The admin password is synchronized by `migrate_demo_emails`. To inspect credentials
locally, read the relevant variables from `.env.demo`; never paste the file into
tickets, chat, logs or source control. To view the local demo login values on your own machine, run `grep -E '^(BOOTSTRAP_ADMIN_EMAIL|BOOTSTRAP_ADMIN_PASSWORD|DEMO_RISK_PASSWORD|DEMO_FRAUD_PASSWORD|DEMO_COMPLIANCE_PASSWORD)=' .env.demo`. This prints secrets to your terminal; do not paste the output into chat, issues or logs. If a credential has been disclosed, rotate it.

Generated passwords returned by the admin API are shown once. Deliver them through
an approved secret-sharing channel and require users to change them through the
institution's password-reset process. Do not place them in audit details or logs.
