# CI/CD and Docker deployment

## Continuous integration and image publishing

GitHub Actions runs repository CI on pull requests and pushes to `master`. The Docker Hub publish workflow builds and scans the API, frontend, and database-backup images before publishing them to:

- `docker.io/mahshamim/sovereign-ai-api`
- `docker.io/mahshamim/sovereign-ai-web`
- `docker.io/mahshamim/sovereign-ai-database-backup`

A push to `master` publishes an immutable `sha-<12-character-commit>` tag and updates `latest`. A Git tag such as `v1.2.0` publishes the corresponding semantic version tag as well. Production deployments should use the immutable commit tag or a reviewed release tag, never `latest`.

## Manual production deployment

The supported single-host Docker Compose deployment is documented in [DOCKER-DEPLOYMENT.md](DOCKER-DEPLOYMENT.md). It uses Caddy for HTTPS, keeps internal service ports private, persists state in named volumes, and provides a deployment script with Compose validation and health waiting.

No automatic SSH deployment is enabled by this workflow. A server operator must configure the production host and secrets, then run:

```bash
bash deploy/production/deploy.sh
```

Do not add private keys, `.env.production`, database credentials, or application encryption keys to GitHub source files.

## Production caveat

Green CI and successful image publishing do not establish production readiness for financial data. Complete independent security review, KMS/HSM key management, institution authorization, tested encrypted off-host backups and restores, disaster recovery, monitoring, and regulatory approval before live use.
