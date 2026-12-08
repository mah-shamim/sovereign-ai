# Operations

## Start / stop
`docker compose up --build -d`
`docker compose down`
`docker compose logs -f api`
`docker compose exec ollama ollama pull qwen2.5:3b`

## Health checks
API: `GET /health`. PostgreSQL has a Compose health check. Ollama model readiness is verified by a successful local chat request.

## Backup
For development: `docker compose exec -T db pg_dump -U sovereign sovereign > backup.sql`.
Production backups must be encrypted, access controlled, retained according to policy, stored separately and regularly restore-tested. Never treat this sample command as a complete DR plan.

## Model and hardware
Choose model size based on measured concurrency, context length, latency, GPU memory and quality. Pin an approved model version/digest in controlled deployment records. Evaluate Bangla and English separately.


## Compose readiness gates

The API exposes a lightweight `GET /health` endpoint. Compose checks this endpoint
inside the API container and marks the API healthy only after it responds. The
frontend waits for the API health state instead of merely waiting for the API
container process to start.

The Ollama container health check uses `ollama list` to verify that its local
server responds. The API and document-ingestion worker wait for this readiness
check before starting. This confirms service availability, not that a requested
model is downloaded or inference-ready; validate the configured model with a
real, bounded inference smoke test before enabling production workloads.

Inspect readiness with:

```bash
docker compose ps
docker inspect --format '{{json .State.Health}}' "$(docker compose ps -q api)"
docker inspect --format '{{json .State.Health}}' "$(docker compose ps -q ollama)"
```

Health checks are not a substitute for external monitoring, dependency SLOs,
load/chaos testing, backup restoration, or a disaster-recovery exercise.


## Encrypted PostgreSQL backup worker

The optional Compose `backup` profile runs a PostgreSQL 16 logical-backup worker.
It streams `pg_dump` output directly through AES-256-GCM; plaintext database dumps
are not written to disk. The encrypted temporary archive is authenticated locally
before it is uploaded to a separate S3-compatible bucket using TLS and S3
server-side encryption. The worker repeats at the configured interval (default
24 hours; minimum 300 seconds) and exits on backup failure so the container
restart policy can retry it.

Configure these values in the deployment environment or secret manager:

- `DATABASE_BACKUP_S3_BUCKET`: dedicated database-backup bucket, distinct from
  all three quarantine evidence buckets.
- **Production:** `DATABASE_BACKUP_KMS_KEY_ID` (AWS KMS key ARN/alias) and
  `DATABASE_BACKUP_KMS_REGION`. The worker calls `GenerateDataKey(AES_256)`
  per backup and stores only the wrapped data key inside the SQDB2 envelope.
  Restore calls KMS `Decrypt` with a fixed encryption context. Grant the worker
  `kms:GenerateDataKey` and the restore operator `kms:Decrypt` on this key only.
  Use a customer-managed KMS key, key policy, CloudTrail, rotation and key
  disable/deletion safeguards. Do not grant broad KMS access.
- **Local/demo only:** `DATABASE_BACKUP_ENCRYPTION_KEY`, a base64-encoded random
  32-byte AES key. Static-key fallback is refused when `ENVIRONMENT=production`.
- KMS endpoint override for isolated testing: `DATABASE_BACKUP_KMS_ENDPOINT_URL`.
  Never point a production deployment at a local KMS emulator.
Production startup validation requires both KMS settings, rejects the local
`DATABASE_BACKUP_ENCRYPTION_KEY` fallback, and rejects
`DATABASE_BACKUP_KMS_ENDPOINT_URL` overrides. Production must use the
institution's approved AWS KMS endpoint and workload identity/least-privilege
IAM policy.
- `DATABASE_BACKUP_S3_REGION` and optional
  `DATABASE_BACKUP_S3_ENDPOINT_URL` for the object provider.
- `DATABASE_BACKUP_S3_VERIFY_TLS=true` and provider credentials or workload
  identity with least-privilege write access to the dedicated bucket.
- `DATABASE_BACKUP_INTERVAL_SECONDS=86400` (default).

Start the worker explicitly:

```bash
docker compose --profile backup up -d --build database-backup
docker compose logs -f database-backup
```

Run a one-time local encryption/authentication dry-run from the backup image
without uploading:

```bash
docker compose --profile backup run --rm --entrypoint python database-backup -m app.scripts.database_backup --dry-run
```

This worker produces encrypted logical backups; it does not prove a full
application restore, define retention, configure bucket versioning/Object Lock,
cross-region replication, KMS custody, or meet an institution's RPO/RTO. Those
must be provisioned and verified separately. A restore drill must restore into
an isolated PostgreSQL instance and validate migrations, row counts, tenant RLS,
and application workflows before claiming disaster-recovery readiness. Do not
use the synthetic demo database as a production backup test.


### Isolated encrypted-backup restore verification

The backup worker image also contains an operator-run restore verifier. It downloads
one selected encrypted object, authenticates the complete AES-256-GCM archive
before starting pg_restore, then decrypts directly into pg_restore over stdin.
No plaintext archive is written to disk. The target database must be a separately
provisioned empty database on a different PostgreSQL host whose name ends in _restore_test. The tool never drops
or cleans the target; conflicting objects cause pg_restore to fail. It then checks
that at least one user table exists and reports the plaintext SHA-256, byte count,
and user-table count.

Provision an isolated PostgreSQL 16 instance and empty database, with network
access only from the operator's backup container. The verifier compares the target host against the configured source DATABASE_URL and rejects the same host. Use a dedicated restore role
with only the permissions needed to create and populate objects in that test
database. Do not point this at production or the live demo database.

Example (PowerShell):

```powershell
$env:DATABASE_RESTORE_TARGET_URL = "postgresql://restore_user:REDACTED@restore-db:5432/sovereign_restore_test?sslmode=verify-full"
docker compose --profile backup run --rm -e DATABASE_RESTORE_TARGET_URL --entrypoint python database-backup -m app.scripts.database_restore_verify --bucket "$env:DATABASE_BACKUP_S3_BUCKET" --object-key "postgresql/YYYY/MM/DD/backup-id.sqdb"
```

Example (Bash):

```bash
export DATABASE_RESTORE_TARGET_URL='postgresql://restore_user:REDACTED@restore-db:5432/sovereign_restore_test?sslmode=verify-full'
docker compose --profile backup run --rm -e DATABASE_RESTORE_TARGET_URL --entrypoint python database-backup -m app.scripts.database_restore_verify --bucket "$DATABASE_BACKUP_S3_BUCKET" --object-key 'postgresql/YYYY/MM/DD/backup-id.sqdb'
```

The URL is passed to the process only through environment variables; use shell
history controls and a secret manager rather than embedding real credentials in
shared scripts. The verifier's success proves archive authentication, pg_restore
completion and a basic user-table check only. It does not prove application-level
correctness, row-count reconciliation, tenant RLS policy correctness, point-in-time
recovery, object-store replication, retention or a measured RPO/RTO. Run institution-
specific row-count, migration, RLS and workflow checks and retain signed evidence.


### Dedicated PostgreSQL backup role

Do not run the backup worker with the application owner or migration superuser.
Provision a dedicated login role once, using a database administrator connection.
The role is NOSUPERUSER, cannot create databases or roles, has no write grants,
and is granted BYPASSRLS so institution-wide logical dumps include rows hidden
by tenant row-level security. Treat this role as a sensitive read-only credential:
it can read all tenant data. Restrict network access to the backup worker, store
its password in a secret manager, rotate it, and audit every use.

Set these variables in the protected operator environment (do not pass the
password with psql -v, where it may appear in process arguments):

- MIGRATION_DATABASE_URL: administrator connection used only for provisioning
- BACKUP_ROLE_NAME: dedicated role name, for example sovereign_backup
- BACKUP_ROLE_PASSWORD: randomly generated high-entropy password
- DB_OBJECT_OWNER: role that owns application tables and creates future objects

Run once from the repository root:

```bash
psql "$MIGRATION_DATABASE_URL" -f backend/app/scripts/provision_backup_role.sql
```

Then set the backup worker's MIGRATION_DATABASE_URL (or DATABASE_URL) to
the dedicated backup role URL. Keep the application runtime URL separate.
The SQL grants SELECT on existing public-schema tables/sequences and configures
default SELECT privileges for objects created by DB_OBJECT_OWNER. If the
institution uses additional schemas or multiple object owners, review and extend
the grants explicitly before use. BYPASSRLS is intentionally powerful; it is
not least-privilege in the sense of tenant isolation, but is the minimum database
capability needed for a complete all-tenant logical backup under RLS. Do not use
this role for application queries or restore operations.

This provisioning script is a template and has not been executed against a
customer database. Validate grants with the institution DBA, confirm pg_dump
completeness, and retain an access-review record before enabling scheduled
backups.

### AWS KMS envelope encryption

For production backup encryption, set `DATABASE_BACKUP_KMS_KEY_ID` to a
customer-managed symmetric KMS key ARN or alias and `DATABASE_BACKUP_KMS_REGION`.
Each backup uses a fresh 256-bit data key from KMS `GenerateDataKey`; the
plaintext data key exists only in worker memory, while the KMS-wrapped data key
is embedded in the authenticated SQDB2 archive header. AES-256-GCM encrypts the
pg_dump stream. The restore verifier calls KMS `Decrypt` to unwrap the data key
and authenticates the entire archive before pg_restore starts.

The worker role needs `kms:GenerateDataKey`; the restore role needs
`kms:Decrypt`. Restrict both to the one key ARN and the approved encryption
context `purpose=sovereign-ai-postgresql-backup, format=SQDB2`. Enable CloudTrail
KMS data events as appropriate, configure automatic key rotation, protect key
disable/deletion with change control, and test recovery after rotation. KMS key
rotation does not re-encrypt existing S3 objects: old key material must remain
available until all retained backups encrypted under it expire or are migrated.

This is application-level KMS integration code, not evidence that an institution
has supplied a real key, configured IAM/key policies, enabled audit logging,
performed rotation/recovery drills, or proven custody. Production backup refuses
the static-key path when `ENVIRONMENT=production`.
