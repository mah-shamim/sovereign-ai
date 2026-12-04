# API reference

Base path: `/api/v1`

| Method | Path | Role / purpose |
|---|---|---|
| POST | `/auth/login` | Authenticate; returns bearer token |
| GET | `/me` | Authenticated identity and tenant |
| POST | `/ai/chat` | Authenticated local AI chat (`language`: `en` or `bn`) |
| POST | `/documents` | Admin/compliance role; add tenant knowledge |
| POST | `/financial/transactions/analyze` | Risk/fraud analyst; demo heuristic |
| GET | `/financial/alerts` | Authenticated tenant alerts |
| PATCH | `/financial/alerts/{id}` | Analyst/admin updates review status |
| GET | `/admin/overview` | Institution/platform admin counts |

Interactive OpenAPI is available at `/docs` in development.

## Document quarantine

| Method | Path | Permission | Purpose |
|---|---|---|---|
| GET | `/documents/quarantine` | `documents.quarantine.read` | List tenant-scoped quarantine metadata only |
| PATCH | `/documents/quarantine/{evidence_id}/review` | `documents.quarantine.review` | Record `confirmed_malicious` or `false_positive` review; never releases bytes |
| PATCH | `/documents/quarantine/{evidence_id}/legal-hold` | `documents.quarantine.hold` | Place or release legal hold with a reason/audit record |

Malware-positive uploads are encrypted with AES-256-GCM before storage. The default backend is the private persistent filesystem volume. Set `QUARANTINE_STORAGE_BACKEND=s3` to use a private, pre-created S3-compatible bucket (AWS S3, MinIO or another compatible service). Configure `QUARANTINE_S3_ENDPOINT_URL`, bucket, region, access key and secret key through the deployment secret manager. Production requires TLS certificate verification. Object keys use a one-way tenant namespace plus an opaque UUID; original filenames are not used in object keys. The application never makes the bucket public and provides no evidence download or restore endpoint.

The retention worker checks storage availability before marking records pending. It removes object bytes before deleting metadata; transient storage failures leave the pending row for retry. Legal-held evidence is excluded. A missing object is recorded in the audit event. Existing filesystem objects are not automatically migrated to S3: use a separately verified, idempotent migration procedure and retain the source volume until checksums and counts reconcile.

S3 bucket versioning, replication, lifecycle policy, Object Lock/WORM and backup retention must be configured and tested at the storage-provider level. This application increment does not claim immutable storage, secure erasure, replicated backup, or a completed disaster-recovery certification.


Operator-run filesystem migration, encrypted backup and isolated restore verification commands are documented in `docs/QUARANTINE_STORAGE.md`. These are maintenance utilities, not HTTP endpoints; they do not delete source evidence or change active database metadata.
