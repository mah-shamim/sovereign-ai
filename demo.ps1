$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
docker info *> $null
if ($LASTEXITCODE -ne 0) { throw "Docker Desktop/Engine is not running. Start Docker Desktop and retry." }
if (-not (Test-Path ".env.demo")) {
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  function New-HexSecret([int]$bytes = 32) {
    $buffer = New-Object byte[] $bytes
    $rng.GetBytes($buffer)
    return ([BitConverter]::ToString($buffer).Replace("-", "")).ToLowerInvariant()
  }
  function New-Base64Secret([int]$bytes = 32) {
    $buffer = New-Object byte[] $bytes
    $rng.GetBytes($buffer)
    return [Convert]::ToBase64String($buffer)
  }
  $adminPassword = New-HexSecret 16
  $riskPassword = New-HexSecret 16
  $fraudPassword = New-HexSecret 16
  $compliancePassword = New-HexSecret 16
  @"
SOVEREIGN_ENV_FILE=.env.demo
SOVEREIGN_AI_VERSION=sha-151c7ed0c182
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
BOOTSTRAP_ADMIN_PASSWORD=$adminPassword
DEMO_RISK_PASSWORD=$riskPassword
DEMO_FRAUD_PASSWORD=$fraudPassword
DEMO_COMPLIANCE_PASSWORD=$compliancePassword
OLLAMA_MODEL=qwen2.5:3b
CORS_ORIGINS=http://localhost:3000
EMAIL_OUTBOX_ENCRYPTION_KEY=$(New-Base64Secret)
CLAMAV_ENABLED=true
"@ | Set-Content -Encoding ascii ".env.demo"
  $rng.Dispose()
}
# Ensure each internal mock Banker API has a distinct, local-only signing key.
$envContent = Get-Content ".env.demo"
foreach ($bank in @("06", "07", "08", "09", "10")) {
  $keyName = "BANKER_${bank}_HMAC_KEY"
  if (-not ($envContent | Where-Object { $_.StartsWith("$keyName=") })) {
    $keyBytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Fill($keyBytes)
    $keyValue = ([BitConverter]::ToString($keyBytes).Replace("-", "")).ToLowerInvariant()
    $envContent += "$keyName=$keyValue"
  }
}
Set-Content -Encoding ascii ".env.demo" $envContent

if ($envContent | Where-Object { $_ -like 'SOVEREIGN_AI_VERSION=*' }) {
  $envContent = $envContent -replace '^SOVEREIGN_AI_VERSION=.*', 'SOVEREIGN_AI_VERSION=sha-151c7ed0c182'
} else {
  $envContent += 'SOVEREIGN_AI_VERSION=sha-151c7ed0c182'
}
Set-Content -Encoding ascii ".env.demo" $envContent
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo pull
if ($LASTEXITCODE -ne 0) { throw "Pulling the pinned Docker images failed." }
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo up -d --no-build
if ($LASTEXITCODE -ne 0) { throw "Docker Compose startup failed." }
Write-Host "Waiting for the local model download and synthetic demo seed to finish..."
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo wait demo-seed
if ($LASTEXITCODE -ne 0) { throw "Demo data seeding failed." }
$seedId = docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo ps --all -q demo-seed
$seedExit = docker inspect --format '{{.State.ExitCode}}' $seedId
if ($seedExit -ne "0") {
  docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs demo-seed
  throw "Synthetic demo data seeding failed."
}
Write-Host ""
Write-Host "Frontend: http://localhost:3000"
Write-Host "API docs: http://localhost:8000/docs"
function Get-DemoValue([string]$key) {
  $line = Get-Content ".env.demo" | Where-Object { $_.StartsWith("$key=") } | Select-Object -First 1
  if ($line) { return $line.Substring($key.Length + 1) }
  return ""
}
Write-Host "Demo admin: admin@sovereigndemo.local / $(Get-DemoValue BOOTSTRAP_ADMIN_PASSWORD)"
Write-Host "Risk analyst: risk.analyst@sovereigndemo.local / $(Get-DemoValue DEMO_RISK_PASSWORD)"
Write-Host "Fraud analyst: fraud.analyst@sovereigndemo.local / $(Get-DemoValue DEMO_FRAUD_PASSWORD)"
Write-Host "Compliance officer: compliance.officer@sovereigndemo.local / $(Get-DemoValue DEMO_COMPLIANCE_PASSWORD)"
Write-Host "Check seed/model logs with: docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs -f demo-seed ollama-model-init"
, 'SOVEREIGN_AI_VERSION=sha-151c7ed0c182'
if (-not ($envContent -match '^SOVEREIGN_AI_VERSION=')) {
  $envContent += 'SOVEREIGN_AI_VERSION=sha-151c7ed0c182'
}
Set-Content -Encoding ascii ".env.demo" $envContent
Write-Host "Starting Sovereign Demo Bank. Initial image/model downloads may take several minutes."
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo pull
if ($LASTEXITCODE -ne 0) { throw "Pulling the pinned Docker images failed." }
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo up -d --no-build
if ($LASTEXITCODE -ne 0) { throw "Docker Compose startup failed." }
Write-Host "Waiting for the local model download and synthetic demo seed to finish..."
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo wait demo-seed
if ($LASTEXITCODE -ne 0) { throw "Demo data seeding failed." }
$seedId = docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo ps --all -q demo-seed
$seedExit = docker inspect --format '{{.State.ExitCode}}' $seedId
if ($seedExit -ne "0") {
  docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs demo-seed
  throw "Synthetic demo data seeding failed."
}
Write-Host ""
Write-Host "Frontend: http://localhost:3000"
Write-Host "API docs: http://localhost:8000/docs"
function Get-DemoValue([string]$key) {
  $line = Get-Content ".env.demo" | Where-Object { $_.StartsWith("$key=") } | Select-Object -First 1
  if ($line) { return $line.Substring($key.Length + 1) }
  return ""
}
Write-Host "Demo admin: admin@sovereigndemo.local / $(Get-DemoValue BOOTSTRAP_ADMIN_PASSWORD)"
Write-Host "Risk analyst: risk.analyst@sovereigndemo.local / $(Get-DemoValue DEMO_RISK_PASSWORD)"
Write-Host "Fraud analyst: fraud.analyst@sovereigndemo.local / $(Get-DemoValue DEMO_FRAUD_PASSWORD)"
Write-Host "Compliance officer: compliance.officer@sovereigndemo.local / $(Get-DemoValue DEMO_COMPLIANCE_PASSWORD)"
Write-Host "Check seed/model logs with: docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs -f demo-seed ollama-model-init"
