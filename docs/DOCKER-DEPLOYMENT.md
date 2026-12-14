# Sovereign AI — Docker production deployment

This guide deploys the published Docker Hub images on one Ubuntu/Docker host using Docker Compose and Caddy-managed HTTPS.

## Architecture

- Caddy is the only public application entry point (TCP 80/443 and UDP 443).
- Caddy routes `/api/*` to the API and all other paths to the Nuxt frontend.
- PostgreSQL, Ollama, API, workers, frontend, database backup worker, and ClamAV stay on the private Compose network.
- Named volumes persist PostgreSQL, Ollama models, ClamAV signatures, quarantine files, and Caddy certificates.
- Ollama models are pulled by a one-shot model-puller service before the API starts.
- ClamAV runs as a private scanner service on the Compose network; its signature database persists in a named volume. The API and document worker wait until the scanner health check passes before starting.
- A dedicated PostgreSQL backup image runs scheduled logical backups to a separate S3 bucket using AWS KMS envelope encryption. AWS credentials are scoped to this worker; the frontend receives no production `.env` secrets.
- The Nuxt container receives only its public/runtime settings, not `.env.production`. Static backup AWS credentials are blanked in application workers, and SMTP login credentials are blanked outside the email worker.
- Application images are selected by an immutable `IMAGE_TAG`; do not deploy `latest`.

## 1. Server prerequisites

Use a supported Ubuntu LTS host with Docker Engine and the Docker Compose v2 plugin. Allow inbound SSH plus TCP 80/443 and UDP 443 in the cloud firewall. Point the domain's A record (and AAAA record only if IPv6 is configured) to the server. Do not expose PostgreSQL port 5432, Ollama 11434, API 8000, or frontend 3000 publicly.

Install Docker using the official Docker Engine instructions: https://docs.docker.com/engine/install/ubuntu/

## 2. Get the release

```bash
git clone https://github.com/mah-shamim/sovereign-ai.git
cd sovereign-ai
```

Set `IMAGE_TAG` in `.env.production` to the immutable `sha-<commit>` tag from the latest successful **Publish Sovereign AI images to Docker Hub** workflow. Confirm that the exact same tag exists in all three repositories before deploying:
- `docker.io/mahshamim/sovereign-ai-api`
- `docker.io/mahshamim/sovereign-ai-web`
- `docker.io/mahshamim/sovereign-ai-database-backup`

Do not use `latest` in production. The deployment template deliberately contains a placeholder until you select a published release.

## 3. Configure production secrets

```bash
cp deploy/production/.env.production.example .env.production
nano .env.production
chmod 600 .env.production
```

Set a real DNS hostname in `DOMAIN`, a monitored email in `ACME_EMAIL`, and matching HTTPS origins/URLs in `CORS_ORIGINS` and `PASSWORD_RESET_URL`. Configure SSO callback URLs only if you are enabling OIDC/SAML. Replace the tenant ID/name and admin email with real institution-specific values, and use a unique bootstrap administrator password. Generate independent secrets; do not reuse keys:

```bash
openssl rand -hex 32   # generate a password/secret value
openssl rand -base64 32 # generate a 32-byte encryption key
```

Replace every `REPLACE_*` placeholder with real infrastructure values and unique generated secrets. Never commit `.env.production`, send it in chat, or paste its contents into support tickets. The file is used for Compose variable interpolation and selected backend container environment injection. Keep `CLAMAV_ENABLED=true`, `CLAMAV_HOST=clamav`, and `CLAMAV_PORT=3310`; do not disable scanning to bypass startup validation.

### Required external services

Create four distinct private S3 buckets in your AWS account:
1. `QUARANTINE_S3_BUCKET`: primary encrypted document evidence.
2. `QUARANTINE_S3_BACKUP_BUCKET`: destination for an S3 replication rule from the primary evidence bucket.
3. `QUARANTINE_S3_RESTORE_TEST_BUCKET`: isolated target for periodic restore/DR exercises.
4. `DATABASE_BACKUP_S3_BUCKET`: PostgreSQL backup objects; must be different from all three evidence buckets.

Enable bucket versioning and default encryption, block public access, and configure lifecycle/retention according to your institution's policy. The application writes evidence to the primary quarantine bucket; it does **not** itself copy evidence into the backup or restore-test buckets. Configure and test S3 replication outside the application. The backup worker writes database archives only to the dedicated database-backup bucket.

Set `QUARANTINE_S3_REGION`, `DATABASE_BACKUP_S3_REGION`, `DATABASE_BACKUP_KMS_REGION`, and `AWS_REGION` to actual AWS regions. For AWS S3, leave endpoint URL fields empty. For S3-compatible storage, use an HTTPS endpoint and verify provider-specific KMS support; database KMS envelope encryption currently uses AWS KMS.

The quarantine S3 access key is consumed by backend services and should have only the required object access to the primary evidence bucket. The database backup worker uses the AWS SDK credential chain; prefer a least-privilege EC2 instance profile that grants database-backup bucket upload and KMS `GenerateDataKey`/`Decrypt`. Optional `AWS_ACCESS_KEY_ID`/`AWS_SECRET_ACCESS_KEY` values in this file are passed only to the database-backup container. Do not reuse the quarantine S3 credentials for database backups.

Configure `SMTP_HOST`, a verified `SMTP_FROM`, and optional paired SMTP username/password. Port 587 uses STARTTLS; set `SMTP_USE_SSL=true` only for an implicit-TLS SMTP endpoint. Password reset delivery will not work until the mail provider accepts the sender.

OIDC and SAML are disabled in the template. Leave their URL/metadata fields blank unless the corresponding dedicated encryption key, HTTPS callback/ACS URLs, and provider allowlists/metadata have been configured. Do not put placeholder callback URLs in production.

## 4. Manual deployment

```bash
bash deploy/production/deploy.sh
```

The script validates the resolved Compose model, pulls the exact image tag, starts services, waits up to 10 minutes for the API health endpoint, and checks that the scheduled database-backup worker remains running. It does not delete named volumes. A running backup worker is not proof of a successful upload; inspect its logs and verify the object in S3.

Open `https://DOMAIN` after DNS has propagated and Caddy has obtained a TLS certificate. The API is routed through `https://DOMAIN/api/v1`; API and frontend host ports are intentionally not published.

## 5. Optional GitHub Actions auto-deployment

The repository CI workflow already supports opt-in SSH deployment after a successful push to `master` and successful image publishing.

1. Create a GitHub Actions environment named `production`. Configure required reviewers if manual approval is desired.
2. Add repository Actions variable `ENABLE_PRODUCTION_DEPLOY=true` only after the server is ready.
3. Add these secrets to the `production` environment:

| Secret | Purpose |
|---|---|
| `DEPLOY_HOST` | Server hostname or IP |
| `DEPLOY_USER` | SSH user with permission to run Docker |
| `DEPLOY_SSH_KEY` | Private SSH key for the deploy user |
| `DEPLOY_KNOWN_HOSTS` | Pinned known_hosts entry |
| `DEPLOY_PATH` | Absolute path to the cloned repository on the server |
| `DEPLOY_PORT` | Optional SSH port; defaults to 22 |

4. Clone the public repository into `DEPLOY_PATH`, configure `.env.production` there, and verify DNS/firewall settings.
5. On each eligible master push, the workflow fetches the latest master checkout on the server, validates production Compose configuration, pulls the immutable `sha-<commit>` images, and waits for Compose services to become healthy.

The workflow does not transmit or print `.env.production` or private credentials. Keep the server's production environment file outside Git.

## 6. Verify

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml ps
docker compose --env-file .env.production -f docker-compose.prod.yml logs --tail=200 api
docker compose --env-file .env.production -f docker-compose.prod.yml logs --tail=100 caddy
docker compose --env-file .env.production -f docker-compose.prod.yml logs --tail=100 clamav
docker compose --env-file .env.production -f docker-compose.prod.yml logs --tail=200 database-backup
```

Check the API container health in `docker compose ps`, open the frontend over HTTPS, and test an authenticated API request. Do not publish internal service ports for troubleshooting.

## 7. Update and rollback

To deploy a later published commit manually, change only `IMAGE_TAG` in `.env.production` to that exact Docker Hub tag, then run the deployment script again. To roll back, restore the previous known-good tag and rerun the same script. Keep the previous image tag recorded with each release.

## 8. Operations and data safety

- Inspect service logs with `docker compose ... logs -f SERVICE`.
- Stop/restart without deleting data: `docker compose ... down` or `restart`.
- Never use `docker compose down -v` on a live environment; it deletes persistent database/model/quarantine volumes.
- The database-backup worker uploads client-side AES-256-GCM encrypted PostgreSQL dumps with per-backup AWS KMS data keys. Confirm successful uploads in its logs and the S3 bucket; the worker's container being running alone does not prove a backup succeeded.
- Configure S3 versioning/replication for quarantine evidence and perform a documented restore drill into an isolated database using the restore-test bucket before storing real financial data. The application does not automatically configure bucket replication or certify a restore drill.
- Monitor free disk space, memory, CPU, certificate renewal, backup age, and container health.
- Configure a tested firewall, SSH key-only access, OS security updates, and an external backup destination.

## Production readiness boundary

A successful container start is not a production security certification. Before connecting a real financial institution or processing real customer data, complete independent security review, KMS/HSM-backed key management, approved institution credentials and data agreements, tested backup/restore and disaster recovery, TLS/DNS validation, operational monitoring, and regulatory/compliance sign-off.
