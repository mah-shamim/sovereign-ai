# Sovereign AI — Docker production deployment

This guide deploys the published Docker Hub images on one Ubuntu/Docker host using Docker Compose and Caddy-managed HTTPS.

## Architecture

- Caddy is the only public application entry point (TCP 80/443 and UDP 443).
- Caddy routes `/api/*` to the API and all other paths to the Nuxt frontend.
- PostgreSQL, Ollama, API, workers, and frontend stay on the private Compose network.
- Named volumes persist PostgreSQL, Ollama models, quarantine files, and Caddy certificates.
- Ollama models are pulled by a one-shot model-puller service before the API starts.
- Application images are selected by an immutable `IMAGE_TAG`; do not deploy `latest`.

## 1. Server prerequisites

Use a supported Ubuntu LTS host with Docker Engine and the Docker Compose v2 plugin. Allow inbound SSH plus TCP 80/443 and UDP 443 in the cloud firewall. Point the domain's A record (and AAAA record only if IPv6 is configured) to the server. Do not expose PostgreSQL port 5432, Ollama 11434, API 8000, or frontend 3000 publicly.

Install Docker using the official Docker Engine instructions: https://docs.docker.com/engine/install/ubuntu/

## 2. Get the release

```bash
git clone https://github.com/mah-shamim/sovereign-ai.git
cd sovereign-ai
```

The deployment template defaults to the Docker Hub image tag published for the current master commit at the time this guide was added: `sha-174876c1524d`. Confirm the tag exists in both repositories before deployment:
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

Replace all `REPLACE_*` placeholders. Never commit `.env.production`, send it in chat, or paste its contents into support tickets. The file is used for Compose variable interpolation and container environment injection.

## 4. Validate and deploy

```bash
bash deploy/production/deploy.sh
```

The script validates the resolved Compose model, pulls the exact image tag, starts services, and waits up to 10 minutes for Compose health checks. It does not delete named volumes.

Open `https://DOMAIN` after DNS has propagated and Caddy has obtained a TLS certificate. The API is routed through `https://DOMAIN/api/v1`; API and frontend host ports are intentionally not published.

## 5. Verify

```bash
docker compose --env-file .env.production -f docker-compose.prod.yml ps
docker compose --env-file .env.production -f docker-compose.prod.yml logs --tail=200 api
docker compose --env-file .env.production -f docker-compose.prod.yml logs --tail=100 caddy
```

Check the API container health in `docker compose ps`, open the frontend over HTTPS, and test an authenticated API request. Do not publish internal service ports for troubleshooting.

## 6. Update and rollback

To deploy a later published commit, change only `IMAGE_TAG` in `.env.production` to that exact Docker Hub tag, then run the deployment script again. To roll back, restore the previous known-good tag and rerun the same script. Keep the previous image tag recorded with each release.

## 7. Operations and data safety

- Inspect service logs with `docker compose ... logs -f SERVICE`.
- Stop/restart without deleting data: `docker compose ... down` or `restart`.
- Never use `docker compose down -v` on a live environment; it deletes persistent database/model/quarantine volumes.
- Configure encrypted off-host PostgreSQL and quarantine backups, and perform a restore drill before storing real financial data.
- Monitor free disk space, memory, CPU, certificate renewal, backup age, and container health.
- Configure a tested firewall, SSH key-only access, OS security updates, and an external backup destination.

## Production readiness boundary

A successful container start is not a production security certification. Before connecting a real financial institution or processing real customer data, complete independent security review, KMS/HSM-backed key management, approved institution credentials and data agreements, tested backup/restore and disaster recovery, TLS/DNS validation, operational monitoring, and regulatory/compliance sign-off.
