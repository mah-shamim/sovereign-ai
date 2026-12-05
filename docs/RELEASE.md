# v1.0.0 release and image operations

## Release scope

Sovereign AI v1.0.0 is a versioned platform foundation/starter release. It is **not** a certified core-banking system, a validated fraud/credit model, or evidence of regulatory approval. Production financial data and automated financial decisions remain out of scope until the institution completes independent security, privacy, legal/regulatory and model-risk acceptance.

## Immutable image references

The release workflow publishes both API and web images to Docker Hub using:
- `docker.io/mahshamim/sovereign-ai-api:<version>`
- `docker.io/mahshamim/sovereign-ai-web:<version>`

The same images also receive `latest`. For controlled deployments, use the explicit version tag, not `latest`. Worker containers use the API image.

For the current commit build, the immutable tag is `sha-263038c4c7f9`. For the v1.0.0 release tag, use `1.0.0` (the Git tag is `v1.0.0`).

## Pull a pinned release

Set the release version in `.env`:

```dotenv
SOVEREIGN_AI_VERSION=1.0.0
API_IMAGE=docker.io/mahshamim/sovereign-ai-api
WEB_IMAGE=docker.io/mahshamim/sovereign-ai-web
```

Then run from the repository root:

```bash
docker compose pull
docker compose up -d --no-build
docker compose ps
docker compose logs --tail=100 api
```

For the previous immutable commit build, set `SOVEREIGN_AI_VERSION=sha-263038c4c7f9`.

## Build from source

```bash
docker compose up --build -d
```

## Release acceptance checklist

Before using the release in a real institution, the release owner must record evidence for all applicable items:

- [ ] Independent penetration test and remediation sign-off.
- [ ] Threat model, privacy/data-flow review and legal/regulatory assessment.
- [ ] Model inventory, Bangla/English evaluation, bias and model-risk approval.
- [ ] IdP configuration, SSO certificate lifecycle and MFA policy review.
- [ ] TLS, ingress hardening, network segmentation and trusted-proxy configuration.
- [ ] Secrets manager/KMS integration and tested key rotation/recovery procedures.
- [ ] Encrypted off-host backups and successful restore/disaster-recovery exercise.
- [ ] External WORM/SIEM audit retention, monitoring, alerting and incident response.
- [ ] Load, resilience, failover and operational runbook exercises.
- [ ] Human approval and operational controls preventing automated financial execution based on prototype scores.

A green GitHub Actions run and a successful Docker image scan are necessary engineering checks, not substitutes for this acceptance evidence.

## Current known limitations

- Fraud/risk scores are prototype heuristics, not validated models; they must not autonomously approve, reject, freeze or block activity.
- SAML supports SP-initiated sign-in only; IdP-initiated SSO and Single Logout are not implemented. AuthnRequests are not signed.
- Audit hash chaining is database-local and is not independent WORM storage.
- Approval records implement maker-checker workflow but do not automatically enforce all downstream business actions.
- Production infrastructure, institution-specific policies and independent certification are not supplied by this repository.
