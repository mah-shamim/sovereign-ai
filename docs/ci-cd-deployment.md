# CI/CD and Docker deployment

## Continuous integration and image publishing

GitHub Actions runs repository CI on pull requests and pushes to `master`. The Docker Hub publish workflow builds and scans the API, frontend, and database-backup images before publishing them to:

- `docker.io/mahshamim/sovereign-ai-api`
- `docker.io/mahshamim/sovereign-ai-web`
- `docker.io/mahshamim/sovereign-ai-database-backup`

A push to `master` publishes an immutable `sha-<12-character-commit>` tag and updates `latest`. A Git tag such as `v1.2.0` publishes the corresponding semantic version tag as well. Production deployments should use the immutable commit tag or a reviewed release tag, never `latest`.

## Production Docker deployment

See [DOCKER-DEPLOYMENT.md](DOCKER-DEPLOYMENT.md) for the production Compose stack, Caddy HTTPS proxy, environment template, manual deployment script, update/rollback procedure, and data-safety requirements.

The CI workflow validates both the development and production Compose configurations. Automatic SSH deployment is opt-in: create the GitHub `production` environment, set `ENABLE_PRODUCTION_DEPLOY=true`, and configure `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, and `DEPLOY_PATH` as environment secrets. The deployment job runs only after the master push has passed CI and Docker image publishing. It updates the server's master checkout, validates Compose, pulls the immutable commit-tagged images, and waits for service health.

Manual deployment is also supported with:

```bash
bash deploy/production/deploy.sh
```

Do not add private keys, `.env.production`, database credentials, or application encryption keys to GitHub source files.

## Production caveat

Green CI and successful image publishing do not establish production readiness for financial data. Complete independent security review, KMS/HSM key management, institution authorization, tested encrypted off-host backups and restores, disaster recovery, monitoring, and regulatory approval before live use.
