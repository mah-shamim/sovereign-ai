$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker Desktop/Engine is not running. Start Docker Desktop and retry." }
if (-not (Test-Path ".env.demo")) {
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  function New-HexSecret([int]$bytes = 32) {
    $buffer = New-Object byte[] $bytes
    $rng.GetBytes($buffer)
    return ([BitConverter]::ToString($buffer).Replace('-', '')).ToLowerInvariant()
  }
  function New-Base64Secret([int]$bytes = 32) {
    $buffer = New-Object byte[] $bytes
    $rng.GetBytes($buffer)
    return [Convert]::ToBase64String($buffer)
  }
  @"
SOVEREIGN_ENV_FILE=.env.demo
SOVEREIGN_AI_VERSION=sha-c89eb6b2cb56
API_IMAGE=docker.io/mahshamim/sovereign-ai-api
WEB_IMAGE=docker.io/mahshamim/sovereign-ai-web
ENVIRONMENT=development
APP_NAME=Sovereign AI - Sovereign Demo Bank
API_PREFIX=/api/v1
POSTGRES_PASSWORD=$(New-HexSecret)
POSTGRES_APP_PASSWORD=$(New-HexSecret)
JWT_SECRET=$(New-HexSecret)
JWT_ISSUER=sovereign-ai-demo
ACCESS_TOKEN_MINUTES=30
REFRESH_TOKEN_DAYS=1
MFA_ENCRYPTION_KEY=$(New-Base64Secret)
QUARANTINE_ENCRYPTION_KEY=$(New-Base64Secret)
QUARANTINE_STORAGE_BACKEND=filesystem
QUARANTINE_STORAGE_DIR=/var/lib/sovereign/quarantine
BOOTSTRAP_TENANT_ID=sovereign-demo-bank
BOOTSTRAP_TENANT_NAME=Sovereign Demo Bank (Synthetic)
BOOTSTRAP_ADMIN_EMAIL=admin@sovereigndemo.local
BOOTSTRAP_ADMIN_PASSWORD=DemoOnly-SDB-2026!
OLLAMA_MODEL=qwen2.5:3b
CORS_ORIGINS=http://localhost:3000
EMAIL_OUTBOX_ENCRYPTION_KEY=$(New-Base64Secret)
CLAMAV_ENABLED=true
"@ | Set-Content -Encoding ascii ".env.demo"
  $rng.Dispose()
}
Write-Host "Starting Sovereign Demo Bank. Initial image/model downloads may take several minutes."
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo up --build -d
if ($LASTEXITCODE -ne 0) { throw "Docker Compose startup failed." }
Write-Host ""
Write-Host "Frontend: http://localhost:3000"
Write-Host "API docs: http://localhost:8000/docs"
Write-Host "Demo login: admin@sovereigndemo.local / DemoOnly-SDB-2026!"
Write-Host "Check seed/model logs with: docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs -f demo-seed ollama-model-init"
