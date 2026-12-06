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
- `DATABASE_BACKUP_ENCRYPTION_KEY`: base64-encoded random 32-byte AES key.
  Keep it in a secrets manager/KMS-backed secret store, not source control.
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
