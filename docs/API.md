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

A malware-positive upload is encrypted with AES-256-GCM and written to the private persistent quarantine volume before its metadata and audit event are committed. The API does not provide a download, restore, execute, or release operation. Evidence defaults to a 30-day retention period. A separate worker marks eligible records pending, then removes the encrypted file and metadata in a recoverable two-phase process. Legal-held records are excluded until an authorized user releases the hold with a recorded note. Missing evidence files are reported in the purge audit event. No restore/download endpoint exists. The retention worker runs every hour by default (`QUARANTINE_RETENTION_POLL_SECONDS`); the minimum effective interval is five minutes.
