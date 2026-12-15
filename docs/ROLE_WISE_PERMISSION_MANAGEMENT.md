# Role-wise CRUD Permission Management

The IAM administration API supports tenant-scoped custom roles and explicit permission assignment.

## API

All routes below require the existing `users.manage` permission and the authenticated tenant context.

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/v1/admin/permissions` | Read the permission catalogue |
| GET | `/api/v1/admin/roles` | List shared and tenant roles |
| POST | `/api/v1/admin/roles` | Create a tenant-owned custom role |
| PATCH | `/api/v1/admin/roles/{role_key}` | Rename a tenant-owned custom role |
| DELETE | `/api/v1/admin/roles/{role_key}` | Delete an unused tenant-owned custom role |
| GET | `/api/v1/admin/roles/{role_key}/permissions` | Read explicit permissions for a role |
| PUT | `/api/v1/admin/roles/{role_key}/permissions` | Replace the explicit permission set |

The existing user-management routes continue to assign roles to users, enable/disable accounts and reset passwords.

## CRUD permission model

Permissions are stored as operation-specific keys in the existing `permissions` catalogue and connected to roles through `role_permissions`. The UI presents the exact catalogue as checkboxes; it does not invent CRUD grants. Existing API endpoints remain the source of truth for which operations are actually implemented.

Typical examples include:
- Read: `banking.read`, `risk.read`, `documents.read`
- Create/update: `banking.write`, `compliance.write`, `fraud.cases.write`
- Review/approval: `risk.review`, and other explicit workflow permissions where present

Not every domain has separate create/update/delete keys. If the backend exposes one `*.write` permission, the UI must not pretend that it is independently configurable into CRUD operations. Add a new permission key only alongside a real backend endpoint dependency and tests.

## Guardrails

- Wildcard `*` assignments are rejected.
- Shared/system roles are read-only. Create a tenant-owned custom role to tailor access.
- Custom roles cannot use reserved elevated role keys.
- Only a platform administrator may grant privileged IAM permissions (such as `users.manage`).
- Role deletion is rejected while users remain assigned.
- Every mutation is tenant-scoped and audited.
- System Admin navigation visibility does not grant API access. Every endpoint still checks its explicit permission and tenant/object scope.
- Role-permission changes are evaluated by backend authorization on subsequent requests; reload the application to refresh the navigation permission snapshot.

## Operational verification

After pulling the branch, run the backend tests and frontend build in the local Docker environment. Then verify with at least two non-admin test roles:
1. A read-only role can list allowed records but receives 403 on write endpoints.
2. A writer can create/update only endpoints covered by its explicit permission keys.
3. A reviewer can call review endpoints only when granted the review key.
4. Cross-tenant records remain inaccessible even when the same permission is granted.
5. A tenant administrator cannot edit shared/system roles or grant privileged IAM permissions.
