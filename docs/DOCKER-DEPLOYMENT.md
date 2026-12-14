# Sovereign AI — Docker production deployment

This guide deploys the published Docker Hub images on one Ubuntu/Docker host using Docker Compose and Caddy-managed HTTPS.

## Architecture

- Caddy is the only public application entry point (TCP 80/443 and UDP 443).
- Caddy routes `/api/*` to the API and all other paths to the Nuxt frontend.
- PostgreSQL, Ollama, API, workers, and frontend stay on the private Compose network.
- Named volumes persist PostgreSQL, Ollama models, ClamAV signatures, quarantine files, and Caddy certificates.
- Ollama models are pulled by a one-shot model-puller service before the API starts.
- ClamAV runs as a private scanner service on the Compose network; its signature database persists in a named volume. The API and document worker wait until the scanner health check passes before starting.
- Application images are selected by an immutable `IMAGE_TAG`; do not deploy `latest`.

## 1. Server prerequisites

Use a supported Ubuntu LTS host with Docker Engine and the Docker Compose v2 plugin. Allow inbound SSH plus TCP 80/443 and UDP 443 in the cloud firewall. Point the domain's A record (and AAAA record only if IPv6 is configured) to the server. Do not expose PostgreSQL port 5432, Ollama 11434, API 8000, or frontend 3000 publicly.

Install Docker using the official Docker Engine instructions: https://docs.docker.com/engine/install/ubuntu/

## 2. Get the release

```bash
git clone https://github.com/mah-shamim/sovereign-ai.git
cd sovereign-ai
```

The deployment template defaults to the Docker Hub image tag published for the current master commit at the time this guide was added: `sha-174876c1524d`. Confirm the tag exists in both repositories before deploying:
- `docker.io/mahshamim/sovereign-ai-api`
- `docker.io/mahshamim/sovereign-ai-web`

## 3. Configure production secrets

```bash
cp deploy/production/.env.production.example .env.production
nano .env.production
chmod 600 .env.production
```

Set a real DNS hostname in `DOMAIN`, a monitored email in `ACME_EMAIL`, and matching HTTPS origins/URLs in `CORS_ORIGINS`, `PASSWORD_RESET_URL`, and SSO callback settings. Use a unique bootstrap administrator password. Generate independent secrets; do not reuse keys:

```bash
openssl rand -hex 32   # generate a password/secret value
openssl rand -base64 32 # generate a 32-byte encryption key
```

Replace all `REPLACE_*` placeholders. Never commit `.env.production`, send it in chat, or paste its contents into support tickets. The file is used for Compose variable interpolation and container environment injection. Keep `CLAMAV_ENABLED=true`, `CLAMAV_HOST=clamav`, and `CLAMAV_PORT=3310`; do not disable scanning to bypass startup validation.

## 4. Manual deployment

```bash
bash deploy/production/deploy.sh
```

The script validates the resolved Compose model, pulls the exact image tag, starts services, and waits up to 10 minutes for Compose health checks. It does not delete named volumes.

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
```

Check the API container health in `docker compose ps`, open the frontend over HTTPS, and test an authenticated API request. Do not publish internal service ports for troubleshooting.

## 7. Update and rollback

To deploy a later published commit manually, change only `IMAGE_TAG` in `.env.production` to that exact Docker Hub tag, then run the deployment script again. To roll back, restore the previous known-good tag and rerun the same script. Keep the previous image tag recorded with each release.

## 8. Operations and data safety

- Inspect service logs with `docker compose ... logs -f SERVICE`.
- Stop/restart without deleting data: `docker compose ... down` or `restart`.
- Never use `docker compose down -v` on a live environment; it deletes persistent database/model/quarantine volumes.
- Configure encrypted off-host PostgreSQL and quarantine backups, and perform a restore drill before storing real financial data.
- Monitor free disk space, memory, CPU, certificate renewal, backup age, and container health.
- Configure a tested firewall, SSH key-only access, OS security updates, and an external backup destination.

## Production readiness boundary

A successful container start is not a production security certification. Before connecting a real financial institution or processing real customer data, complete independent security review, KMS/HSM-backed key management, approved institution credentials and data agreements, tested backup/restore and disaster recovery, TLS/DNS validation, operational monitoring, and regulatory/compliance sign-off.
