#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
if ! docker info >/dev/null 2>&1; then
  echo "Docker Desktop/Engine is not running. Start Docker Desktop and retry." >&2
  exit 1
fi
if [ ! -f .env.demo ]; then
  command -v openssl >/dev/null 2>&1 || { echo "OpenSSL is required to generate demo secrets." >&2; exit 1; }
  JWT_SECRET="$(openssl rand -hex 32)"
  POSTGRES_PASSWORD="$(openssl rand -hex 32)"
  POSTGRES_APP_PASSWORD="$(openssl rand -hex 32)"
  MFA_KEY="$(openssl rand -base64 32 | tr -d '\n')"
  QUARANTINE_KEY="$(openssl rand -base64 32 | tr -d '\n')"
  EMAIL_KEY="$(openssl rand -base64 32 | tr -d '\n')"
  ADMIN_PASSWORD="$(openssl rand -hex 16)"
  RISK_PASSWORD="$(openssl rand -hex 16)"
  FRAUD_PASSWORD="$(openssl rand -hex 16)"
  COMPLIANCE_PASSWORD="$(openssl rand -hex 16)"
  cat > .env.demo <<EOF
SOVEREIGN_ENV_FILE=.env.demo
SOVEREIGN_AI_VERSION=sha-ea95a7b3a6c3
API_IMAGE=docker.io/mahshamim/sovereign-ai-api
WEB_IMAGE=docker.io/mahshamim/sovereign-ai-web
ENVIRONMENT=development
APP_NAME=Sovereign AI — Sovereign Demo Bank
API_PREFIX=/api/v1
POSTGRES_PASSWORD=$POSTGRES_PASSWORD
POSTGRES_APP_PASSWORD=$POSTGRES_APP_PASSWORD
JWT_SECRET=$JWT_SECRET
JWT_ISSUER=sovereign-ai-demo
ACCESS_TOKEN_MINUTES=30
REFRESH_TOKEN_DAYS=1
MFA_ENCRYPTION_KEY=$MFA_KEY
QUARANTINE_ENCRYPTION_KEY=$QUARANTINE_KEY
QUARANTINE_STORAGE_BACKEND=filesystem
QUARANTINE_STORAGE_DIR=/var/lib/sovereign/quarantine
BOOTSTRAP_TENANT_ID=sovereign-demo-bank
BOOTSTRAP_TENANT_NAME=Sovereign Demo Bank (Synthetic)
BOOTSTRAP_ADMIN_EMAIL=admin@example.com
BOOTSTRAP_ADMIN_PASSWORD=$ADMIN_PASSWORD
DEMO_RISK_PASSWORD=$RISK_PASSWORD
DEMO_FRAUD_PASSWORD=$FRAUD_PASSWORD
DEMO_COMPLIANCE_PASSWORD=$COMPLIANCE_PASSWORD
OLLAMA_MODEL=qwen2.5:3b
CORS_ORIGINS=http://localhost:3000
EMAIL_OUTBOX_ENCRYPTION_KEY=$EMAIL_KEY
CLAMAV_ENABLED=true
EOF
  chmod 600 .env.demo 2>/dev/null || true
fi
# Ensure credentials required by the demo seed exist even in older .env.demo files.
command -v openssl >/dev/null 2>&1 || { echo "OpenSSL is required to generate missing demo passwords." >&2; exit 1; }
for key_name in DEMO_RISK_PASSWORD DEMO_FRAUD_PASSWORD DEMO_COMPLIANCE_PASSWORD; do
  current_password="$(sed -n "s/^${key_name}=//p" .env.demo | head -n 1)"
  if [ "${#current_password}" -lt 16 ]; then
    sed -i "/^${key_name}=/d" .env.demo
    printf '%s=%s\n' "$key_name" "$(openssl rand -hex 16)" >> .env.demo
  fi
  unset current_password
done

# Rotate legacy demo credentials once because older local credentials may have been exposed.
if ! grep -q '^DEMO_CREDENTIALS_ROTATED=truefor bank in 01 02 03 04 05 06 07 08 09 10 11; do
  key_name="BANKER_${bank}_HMAC_KEY"
  if ! grep -q "^${key_name}=" .env.demo; then
    printf '%s=%s\n' "$key_name" "$(openssl rand -hex 32)" >> .env.demo
  fi
done

# Ensure the bootstrap password and demo tenant settings exist in older local files.
if ! grep -q '^BOOTSTRAP_ADMIN_PASSWORD=.' .env.demo; then
  sed -i '/^BOOTSTRAP_ADMIN_PASSWORD=/d' .env.demo
  printf 'BOOTSTRAP_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 16)" >> .env.demo
fi
if ! grep -q '^BOOTSTRAP_TENANT_ID=' .env.demo; then
  printf '%s\n' 'BOOTSTRAP_TENANT_ID=sovereign-demo-bank' >> .env.demo
fi
if ! grep -q '^BOOTSTRAP_TENANT_NAME=' .env.demo; then
  printf '%s\n' 'BOOTSTRAP_TENANT_NAME=Sovereign Demo Bank (Synthetic)' >> .env.demo
fi
# Normalize legacy demo identities in an existing local env file without printing secrets.
sed -i \
  -e 's/^BOOTSTRAP_ADMIN_EMAIL=.*/BOOTSTRAP_ADMIN_EMAIL=admin@example.com/' \
  -e 's/admin@example.local/admin@example.com/g' \
  -e 's/admin@sovereigndemo.local/admin@example.com/g' \
  -e 's/risk.analyst@sovereigndemo.local/risk.analyst@example.com/g' \
  -e 's/fraud.analyst@sovereigndemo.local/fraud.analyst@example.com/g' \
  -e 's/compliance.officer@sovereigndemo.local/compliance.officer@example.com/g' .env.demo
ADMIN_PASSWORD="$(sed -n 's/^BOOTSTRAP_ADMIN_PASSWORD=//p' .env.demo | head -n 1)"
if [ "${#ADMIN_PASSWORD}" -lt 16 ]; then
  sed -i '/^BOOTSTRAP_ADMIN_PASSWORD=/d' .env.demo
  printf 'BOOTSTRAP_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 16)" >> .env.demo
fi
unset ADMIN_PASSWORD
chmod 600 .env.demo 2>/dev/null || true

# Upgrade the image pin without replacing local secrets or demo passwords.
awk -F= '$1 == "SOVEREIGN_AI_VERSION" { $0 = "SOVEREIGN_AI_VERSION=sha-ea95a7b3a6c3" } { print }' .env.demo > .env.demo.tmp
mv .env.demo.tmp .env.demo
chmod 600 .env.demo 2>/dev/null || true
echo "Starting Sovereign Demo Bank. Initial image/model downloads may take several minutes."
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo pull
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml build api frontend
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml up -d db
until docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml exec -T db pg_isready -U sovereign -d sovereign >/dev/null 2>&1; do sleep 2; done
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml run --rm --no-deps api alembic upgrade head
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml run --rm --no-deps api python -m app.scripts.migrate_demo_emails
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo up -d --no-build
echo "Waiting for the local model download and synthetic demo seed to finish..."
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo wait demo-seed
SEED_ID="$(docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo ps --all -q demo-seed)"
SEED_EXIT="$(docker inspect --format '{{.State.ExitCode}}' "$SEED_ID")"
if [ "$SEED_EXIT" -ne 0 ]; then
  docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs demo-seed
  echo "Synthetic demo data seeding failed." >&2
  exit 1
fi
echo ""
echo "Frontend: http://localhost:3000"
echo "API docs: http://localhost:8000/docs"
echo "Demo admin: admin@example.com (password stored in .env.demo)"
echo "Risk analyst: risk.analyst@example.com (password stored in .env.demo)"
echo "Fraud analyst: fraud.analyst@example.com (password stored in .env.demo)"
echo "Compliance officer: compliance.officer@example.com (password stored in .env.demo)"
echo "Check seed/model logs with: docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs -f demo-seed ollama-model-init"
 .env.demo; then
  for key_name in BOOTSTRAP_ADMIN_PASSWORD DEMO_RISK_PASSWORD DEMO_FRAUD_PASSWORD DEMO_COMPLIANCE_PASSWORD; do
    sed -i "/^\${key_name}=/d" .env.demo
    printf '%s=%s\\n' "$key_name" "$(openssl rand -hex 16)" >> .env.demo
  done
  printf '%s\\n' 'DEMO_CREDENTIALS_ROTATED=true' >> .env.demo
fi

# Add independent HMAC keys for all eleven isolated mock Banker API containers.
for bank in 01 02 03 04 05 06 07 08 09 10 11; do
  key_name="BANKER_${bank}_HMAC_KEY"
  if ! grep -q "^${key_name}=" .env.demo; then
    printf '%s=%s\n' "$key_name" "$(openssl rand -hex 32)" >> .env.demo
  fi
done

# Ensure the bootstrap password and demo tenant settings exist in older local files.
if ! grep -q '^BOOTSTRAP_ADMIN_PASSWORD=.' .env.demo; then
  sed -i '/^BOOTSTRAP_ADMIN_PASSWORD=/d' .env.demo
  printf 'BOOTSTRAP_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 16)" >> .env.demo
fi
if ! grep -q '^BOOTSTRAP_TENANT_ID=' .env.demo; then
  printf '%s\n' 'BOOTSTRAP_TENANT_ID=sovereign-demo-bank' >> .env.demo
fi
if ! grep -q '^BOOTSTRAP_TENANT_NAME=' .env.demo; then
  printf '%s\n' 'BOOTSTRAP_TENANT_NAME=Sovereign Demo Bank (Synthetic)' >> .env.demo
fi
# Normalize legacy demo identities in an existing local env file without printing secrets.
sed -i \
  -e 's/^BOOTSTRAP_ADMIN_EMAIL=.*/BOOTSTRAP_ADMIN_EMAIL=admin@example.com/' \
  -e 's/admin@example.local/admin@example.com/g' \
  -e 's/admin@sovereigndemo.local/admin@example.com/g' \
  -e 's/risk.analyst@sovereigndemo.local/risk.analyst@example.com/g' \
  -e 's/fraud.analyst@sovereigndemo.local/fraud.analyst@example.com/g' \
  -e 's/compliance.officer@sovereigndemo.local/compliance.officer@example.com/g' .env.demo
ADMIN_PASSWORD="$(sed -n 's/^BOOTSTRAP_ADMIN_PASSWORD=//p' .env.demo | head -n 1)"
if [ "${#ADMIN_PASSWORD}" -lt 16 ]; then
  sed -i '/^BOOTSTRAP_ADMIN_PASSWORD=/d' .env.demo
  printf 'BOOTSTRAP_ADMIN_PASSWORD=%s\n' "$(openssl rand -hex 16)" >> .env.demo
fi
unset ADMIN_PASSWORD
chmod 600 .env.demo 2>/dev/null || true

# Upgrade the image pin without replacing local secrets or demo passwords.
awk -F= '$1 == "SOVEREIGN_AI_VERSION" { $0 = "SOVEREIGN_AI_VERSION=sha-ea95a7b3a6c3" } { print }' .env.demo > .env.demo.tmp
mv .env.demo.tmp .env.demo
chmod 600 .env.demo 2>/dev/null || true
echo "Starting Sovereign Demo Bank. Initial image/model downloads may take several minutes."
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo pull
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml build api frontend
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml up -d db
until docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml exec -T db pg_isready -U sovereign -d sovereign >/dev/null 2>&1; do sleep 2; done
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml run --rm --no-deps api alembic upgrade head
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml run --rm --no-deps api python -m app.scripts.migrate_demo_emails
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo up -d --no-build
echo "Waiting for the local model download and synthetic demo seed to finish..."
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo wait demo-seed
SEED_ID="$(docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo ps --all -q demo-seed)"
SEED_EXIT="$(docker inspect --format '{{.State.ExitCode}}' "$SEED_ID")"
if [ "$SEED_EXIT" -ne 0 ]; then
  docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs demo-seed
  echo "Synthetic demo data seeding failed." >&2
  exit 1
fi
echo ""
echo "Frontend: http://localhost:3000"
echo "API docs: http://localhost:8000/docs"
echo "Demo admin: admin@example.com (password stored in .env.demo)"
echo "Risk analyst: risk.analyst@example.com (password stored in .env.demo)"
echo "Fraud analyst: fraud.analyst@example.com (password stored in .env.demo)"
echo "Compliance officer: compliance.officer@example.com (password stored in .env.demo)"
echo "Check seed/model logs with: docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs -f demo-seed ollama-model-init"
