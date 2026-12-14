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

echo "[3/4] Start/update services and wait for health checks"
"${dc[@]}" up -d --remove-orphans --wait --wait-timeout 600

echo "[4/4] Deployment status"
"${dc[@]}" ps
echo "Deployment command completed. Verify HTTPS, login, API health, and database backup/restore."
