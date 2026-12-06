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
