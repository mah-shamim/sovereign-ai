# P0/P1 evidence verification runbook

This runbook describes the controls present in the repository and the evidence an
institution must collect before relying on them.

## Portable audit export verification

The backend contains:
- a tenant-scoped SHA-256 event-chain verifier;
- a portable export-page verifier;
- an Ed25519 export-manifest signer and verifier.

The portable verifier now binds every event to the export's declared `tenant_id`.
It rejects mixed-tenant pages, malformed chain anchors, malformed event records,
invalid hash encodings, broken previous-hash links and modified event content.
Legacy unhashed records are reported as `legacy_only` and are not described as
cryptographically verified.

The Ed25519 signature authenticates the canonical export manifest, including its
tenant identifier, chain anchor and events. A verifier must obtain the public key
and key-id mapping through an independently trusted channel. A public key shipped
inside the same untrusted export is not a trust anchor.

Example application-level verification:

```python
from app.core.audit_export import verify_audit_export
from app.core.audit_export_signature import verify_export_signature

chain = verify_audit_export(export_payload)
signature = verify_export_signature(export_payload, trusted_public_key_b64)

if chain["valid"] is not True or signature["valid"] is not True:
    raise SystemExit("Audit evidence is not accepted")
```

A valid signature does not prove that the signing key was properly controlled,
that the export is complete, or that an external archive is immutable. Record the
export time window, tenant, query/filter, chain anchor, final hash, signer key ID,
and independently retained manifest digest in the institution's evidence register.

## Quarantine legal hold and retention

The API provides tenant-scoped metadata listing and legal-hold controls:
- `GET /api/v1/documents/quarantine`
- `PATCH /api/v1/documents/quarantine/{evidence_id}/legal-hold`

The caller requires `documents.quarantine.read` or
`documents.quarantine.hold` respectively. Legal-hold placement and release
require a reason/note of at least 10 characters and are hash-chain audited.
Evidence under an active hold is excluded from the expiry purge query. Evidence
already marked pending for purge cannot be newly placed on hold. The purge worker
deletes encrypted bytes before deleting metadata; a retry can reconcile a missing
object after an interrupted run.

Before enabling scheduled purge in an institution:
1. Obtain legal/compliance approval for retention periods and hold-release authority.
2. Confirm storage backup, versioning/Object Lock and recovery policies independently.
3. Run tenant-isolation, hold-preservation, expired-item purge and interrupted-purge tests.
4. Confirm monitoring, alert routing and operator access controls.
5. Preserve an external copy of purge audit evidence and reconcile object inventory.

The repository's filesystem and S3-compatible adapters do not by themselves prove
WORM/Object Lock, legal admissibility, independent custody or regulatory compliance.
Do not enable production purge solely because the application tests pass.

## Remaining external P0 evidence

Production acceptance still requires institution-controlled KMS/HSM key custody,
documented key rotation/recovery exercises, independent penetration testing,
external immutable audit retention, incident-response exercises and signed
risk acceptance. CI success is engineering evidence, not independent assurance.
