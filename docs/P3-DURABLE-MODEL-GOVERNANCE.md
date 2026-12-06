# P3 durable model governance

This increment adds PostgreSQL persistence for model releases, the active-release pointer,
and a tenant-scoped SHA-256 hash-chained governance audit.

## Controls

- All three tables enable and FORCE PostgreSQL row-level security; the application role
  receives no RLS bypass.
- Each store operation uses a transaction-local `app.tenant_id` through the existing
  `db_session` boundary. Missing tenant context fails closed.
- Model versions are unique within a tenant/model pair. Active pointers have a composite
  foreign key to a release in the same tenant.
- The release record binds artifact and prompt SHA-256 digests to a benchmark identifier,
  benchmark pass result, author, independent approver and lifecycle state.
- Audit append uses a per-tenant PostgreSQL advisory transaction lock so concurrent writers
  cannot fork the tenant chain.
- The existing `InMemoryRegistryStore` remains for unit tests only. Production callers
  must inject `SQLAlchemyRegistryStore`; this PR does not silently change app wiring or
  activate any model.

## Migration and verification

The Alembic revision is `0018_durable_model_governance`. The PostgreSQL integration suite
upgrades to head and verifies tenant isolation and audit-chain continuity.

This is a durable application-level audit chain, not an independently administered WORM
archive. Database superusers can still alter data; external immutable retention, signed
exports, key custody and independent audit remain required for institutional acceptance.
