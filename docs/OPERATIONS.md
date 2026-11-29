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
