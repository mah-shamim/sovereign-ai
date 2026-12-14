#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(pwd)"
if [[ ! -f "$ROOT_DIR/docker-compose.prod.yml" ]]; then
  echo "Run this script from the repository root." >&2
  exit 1
fi
cd "$ROOT_DIR"

if [[ ! -f .env.production ]]; then
  echo "Missing .env.production. Copy deploy/production/.env.production.example and configure secrets." >&2
  exit 1
fi
chmod 600 .env.production

dc=(docker compose --env-file .env.production -f docker-compose.prod.yml)

echo "[1/4] Validate production Compose configuration"
"${dc[@]}" config --quiet

echo "[2/4] Pull pinned application and infrastructure images"
"${dc[@]}" pull

echo "[3/4] Start/update services"
"${dc[@]}" up -d --remove-orphans

echo "[4/4] Wait for API readiness (up to 10 minutes)"
ready=0
for attempt in $(seq 1 120); do
  if "${dc[@]}" exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).read()" >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 5
done

if [[ "$ready" -ne 1 ]]; then
  echo "API did not become healthy. Recent service logs:" >&2
  "${dc[@]}" logs --tail=100 api db ollama model-puller clamav database-backup >&2 || true
  exit 1
fi

backup_running="$("${dc[@]}" ps --status running -q database-backup)"
if [[ -z "$backup_running" ]]; then
  echo "Database backup worker is not running. Recent backup logs:" >&2
  "${dc[@]}" logs --tail=200 database-backup >&2 || true
  exit 1
fi

"${dc[@]}" ps
echo "API and scheduled database backup worker are running."
echo "Verify HTTPS, login, the first successful backup upload, and an isolated restore drill."
