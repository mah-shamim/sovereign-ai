# Quarantine object storage operations

## Storage modes

- `filesystem` is the default and continues to use the private Docker volume.
- `s3` uses an S3-compatible private bucket. AWS S3 and self-hosted MinIO are possible endpoints.
- The application encrypts evidence with AES-256-GCM before upload. Object storage receives ciphertext only.
- The object key is `quarantine/{sha256(tenant_id)[0:32]}/{uuid}.sqa`; the original filename and raw tenant ID are not part of the key.
- The HTTP API remains metadata-only. No download or restore endpoint is introduced.

## S3 configuration

Set these variables in the API, document worker (if it needs storage), and retention worker environments:

| Variable | Required | Meaning |
|---|---:|---|
| `QUARANTINE_STORAGE_BACKEND` | Yes | `s3` |
| `QUARANTINE_S3_ENDPOINT_URL` | For S3-compatible endpoint | HTTPS endpoint; may be blank for AWS S3 |
| `QUARANTINE_S3_BUCKET` | Yes | Existing private bucket |
| `QUARANTINE_S3_REGION` | Yes | Region or provider region |
| `QUARANTINE_S3_ACCESS_KEY` | Yes | Dedicated service access key |
| `QUARANTINE_S3_SECRET_KEY` | Yes | Dedicated service secret |
| `QUARANTINE_S3_VERIFY_TLS` | Yes in production | Keep `true` |

Inject credentials using the deployment secret manager. Do not commit real credentials, share them in issue comments, or put them in Docker images.

The service identity needs only bucket listing/health check and object read, write, and delete permissions for the quarantine prefix. Deny public access and ACL-based public grants. Use a dedicated bucket/prefix and do not reuse application user credentials. Bucket policy and IAM permissions must restrict access to the service identity.

## Existing filesystem evidence

Changing `QUARANTINE_STORAGE_BACKEND` does not automatically move old files. Keep the filesystem volume mounted and retain the current backend setting until every live metadata row has been copied and independently verified. Do not delete or detach the source volume as part of a cutover. The storage adapter is intentionally non-destructive; a verified migration utility and backup/restore exercise are separate release gates.

## Backup, replication and immutability

Configure bucket versioning, cross-region replication, lifecycle, backup retention and recovery permissions according to the institution's approved retention policy. Test restoration into an isolated bucket and verify object counts plus decrypted plaintext SHA-256 against tenant metadata before any recovery cutover.

S3 Object Lock/WORM is not enabled by this application. If required, configure it on the provider and prove the retention mode, governance/compliance controls, legal-hold interaction and deletion-denial behavior with provider-level tests. Do not describe the system as WORM or immutable until those tests pass.

## Operational safety

- The retention worker checks that the configured bucket is reachable before marking records pending.
- It verifies object presence, deletes ciphertext first, and only then deletes metadata. Storage errors leave the row pending for retry.
- A missing object is recorded in the append-only audit event; investigate it before treating the retention pass as healthy.
- The database metadata and object store are not a distributed transaction. Monitor pending purge rows and reconcile storage objects against metadata.
- Filesystem unlink and S3 delete markers are not proof of secure erasure from snapshots, versions, backups or provider replicas.
- The feature does not provide disaster-recovery certification, key rotation, DLP or production regulatory approval.
