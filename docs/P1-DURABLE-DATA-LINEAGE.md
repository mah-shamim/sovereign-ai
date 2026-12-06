# P1 durable data lineage

This increment adds `SQLAlchemyLineageChain` backed by PostgreSQL. Events bind tenant,
dataset, action, source reference and actor to a SHA-256 chain. Appends serialize writers
with a tenant-scoped PostgreSQL advisory transaction lock. The table uses ENABLE + FORCE
RLS and grants the application role read/insert only.

The store verifies the full tenant chain and supports dataset-filtered retrieval. It stores
references and metadata, not raw documents, prompts, customer content, credentials or PII.
Callers should use opaque source references (for example a content digest or immutable
object version), and apply redaction before emitting any event metadata.

This is not independent WORM retention: a database owner/superuser can still alter records.
Institutional acceptance still requires external immutable archive/replication, key custody,
retention/legal-hold controls, independent audit and an executed restore/evidence drill.
The in-memory `LineageChain` remains a test/reference implementation; production callers
must explicitly inject `SQLAlchemyLineageChain`.
