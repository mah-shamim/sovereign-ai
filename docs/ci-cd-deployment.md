# Production deployment

## GitHub configuration

Create a GitHub Actions environment named **production**. Add the repository Actions variable `ENABLE_PRODUCTION_DEPLOY=true` only after the server and secrets are ready. Until this opt-in variable is enabled, deployment is skipped while CI and image publishing continue. Add these environment secrets:

| Secret | Purpose |
|---|---|
| `DEPLOY_HOST` | Production server hostname or IP |
| `DEPLOY_USER` | SSH deployment user |
| `DEPLOY_SSH_KEY` | Private SSH key for that user |
| `DEPLOY_KNOWN_HOSTS` | Pinned known_hosts entry for the server |
| `DEPLOY_PATH` | Absolute path to the checked-out deployment directory |
| `DEPLOY_PORT` | Optional SSH port; defaults to 22 |

The GitHub Actions workflow publishes images to GHCR using the repository's `GITHUB_TOKEN`. Ensure the packages are visible to the production server. For private packages, authenticate the server's Docker client to GHCR using a read-only package token.

## Prepare the production server

1. Install Docker Engine and the Docker Compose plugin.
2. Create the deployment directory and check out this repository there.
3. Copy `docker-compose.prod.yml` into that directory.
4. Create `.env.production` in that directory. Never commit it.
5. Ensure the SSH user can run Docker commands and can read the deployment directory.
6. Configure DNS, TLS reverse proxy, firewall rules, backups, monitoring and log retention before exposing the services publicly.

Minimum `.env.production` values:

```dotenv
APP_NAME=Sovereign AI
API_PREFIX=/api/v1
POSTGRES_DB=sovereign
POSTGRES_USER=sovereign
POSTGRES_PASSWORD=REPLACE_WITH_A_LONG_RANDOM_SECRET
JWT_SECRET=REPLACE_WITH_A_RANDOM_SECRET_AT_LEAST_32_CHARACTERS
BOOTSTRAP_ADMIN_EMAIL=admin@example.com
BOOTSTRAP_ADMIN_PASSWORD=REPLACE_WITH_A_UNIQUE_STRONG_PASSWORD
OLLAMA_MODEL=qwen2.5:3b
CORS_ORIGINS=https://your-frontend-domain.example
```

Set `NUXT_PUBLIC_API_BASE` in the same file or in the host environment to the HTTPS API URL, e.g. `https://api.your-domain.example/api/v1`. This API currently needs a browser-reachable API URL; do not use the Docker-only hostname `api` for browser requests.

## Deployment behaviour

- Pull requests and non-master branches run tests, scans and Docker builds only.
- A successful push to `master` publishes immutable `sha-<commit>` tags and `latest` tags to GHCR.
- The production job then connects over SSH and runs `docker compose pull` followed by `docker compose up -d`.
- Configure required reviewers on the GitHub `production` environment to add a manual approval gate.
- The server must already contain `.env.production` and the compose file. The workflow deliberately does not transfer or print secrets.

## Important production caveats

This repository is a development starter. Before using it with real financial data, complete an independent security review, replace the starter token implementation with an audited OIDC/JWT solution, implement database migrations and backup/restore drills, configure TLS and network segmentation, and validate tenant isolation and regulatory controls. A green CI pipeline is not a production security certification.
