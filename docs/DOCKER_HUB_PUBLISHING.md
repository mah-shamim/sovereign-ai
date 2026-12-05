# Docker Hub image publishing

The production Compose file consumes these Docker Hub repositories:

- `docker.io/mahshamim/sovereign-ai-api`
- `docker.io/mahshamim/sovereign-ai-web`

## Configure GitHub Actions

In the repository, open **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret | Value |
|---|---|
| `DOCKERHUB_USERNAME` | Docker Hub account username (must be `mahshamim` for the configured image namespace) |
| `DOCKERHUB_TOKEN` | Docker Hub access token with read/write access to both repositories |

Use a dedicated Docker Hub access token, not the account password. Do not commit credentials to the repository, workflow files, Compose files, or `.env`.

## Publishing behavior

The `.github/workflows/dockerhub-publish.yml` workflow runs for pushes to `master`, version tags matching `v*`, and manual dispatch. The publish job is restricted to `master` and version tags.

Before publishing, it builds both production images and runs Trivy vulnerability scans. Any unfixed CRITICAL or HIGH vulnerability causes the workflow to fail. After successful scans it pushes:

- `latest`
- `sha-<12-character-commit>` on master
- `<version-without-v-prefix>` on a version tag such as `v1.2.3`

BuildKit provenance and SBOM attestations are enabled for both images.

A workflow run started from a non-master branch will not publish images. PR checks do not publish images. Production deployment remains a separate, explicitly gated workflow.

## Run manually

After adding both secrets, use **Actions → Publish Sovereign AI images to Docker Hub → Run workflow** and select `master`. The workflow must complete both validation and publish jobs successfully before the images can be considered published.

## Pull images

```bash
docker pull mahshamim/sovereign-ai-api:latest
docker pull mahshamim/sovereign-ai-web:latest
```

For repeatable production deployments, set `IMAGE_TAG` in the deployment environment to the immutable `sha-<12-character-commit>` tag rather than `latest`.

## Verify

```bash
docker buildx imagetools inspect mahshamim/sovereign-ai-api:latest
docker buildx imagetools inspect mahshamim/sovereign-ai-web:latest
```

A successful GitHub workflow is required evidence of publishing. A configured workflow or successful local build alone does not prove that Docker Hub contains the images.
