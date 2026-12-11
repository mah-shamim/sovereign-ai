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
SOVEREIGN_AI_VERSION=sha-ea95a7b3a6c3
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
BOOTSTRAP_ADMIN_EMAIL=admin@example.com
BOOTSTRAP_ADMIN_PASSWORD=$adminPassword
DEMO_RISK_PASSWORD=$riskPassword
DEMO_FRAUD_PASSWORD=$fraudPassword
DEMO_COMPLIANCE_PASSWORD=$compliancePassword
DEMO_CREDENTIALS_ROTATED=true
OLLAMA_MODEL=qwen2.5:3b
CORS_ORIGINS=http://localhost:3000
EMAIL_OUTBOX_ENCRYPTION_KEY=$(New-Base64Secret)
CLAMAV_ENABLED=true
"@ | Set-Content -Encoding ascii ".env.demo"
  $rng.Dispose()
}
# Ensure all eleven isolated mock Banker API containers have distinct local-only signing keys.
$envContent = Get-Content ".env.demo"
# Rotate legacy demo passwords once; keep the resulting values in the local env file.
if (-not ($envContent | Where-Object { $_ -eq "DEMO_CREDENTIALS_ROTATED=true" })) {
  foreach ($keyName in @("BOOTSTRAP_ADMIN_PASSWORD", "DEMO_RISK_PASSWORD", "DEMO_FRAUD_PASSWORD", "DEMO_COMPLIANCE_PASSWORD")) {
    $envContent = $envContent | Where-Object { -not $_.StartsWith("$keyName=") }
    $bytes = New-Object byte[] 16
    $rotationRng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rotationRng.GetBytes($bytes)
    $rotationRng.Dispose()
    $envContent += "$keyName=$(([BitConverter]::ToString($bytes).Replace('-', '')).ToLowerInvariant())"
  }
  $envContent += "DEMO_CREDENTIALS_ROTATED=true"
}

foreach ($bank in @("01", "02", "03", "04", "05", "06", "07", "08", "09", "10", "11")) {
  $keyName = "BANKER_${bank}_HMAC_KEY"
  if (-not ($envContent | Where-Object { $_.StartsWith("$keyName=") })) {
    $keyBytes = New-Object byte[] 32
    $keyRng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $keyRng.GetBytes($keyBytes)
    $keyRng.Dispose()
    $keyValue = ([BitConverter]::ToString($keyBytes).Replace("-", "")).ToLowerInvariant()
    $envContent += "$keyName=$keyValue"
  }
}
# Repair older local demo files without replacing already provisioned credentials.
if (-not ($envContent | Where-Object { $_.StartsWith("BOOTSTRAP_ADMIN_PASSWORD=") -and $_.Length -gt "BOOTSTRAP_ADMIN_PASSWORD=".Length })) {
  $envContent = $envContent | Where-Object { -not $_.StartsWith("BOOTSTRAP_ADMIN_PASSWORD=") }
  $bytes = New-Object byte[] 16
  $secretRng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  $secretRng.GetBytes($bytes)
  $secretRng.Dispose()
  $envContent += "BOOTSTRAP_ADMIN_PASSWORD=$(([BitConverter]::ToString($bytes).Replace('-', '')).ToLowerInvariant())"
}
if (-not ($envContent | Where-Object { $_.StartsWith("BOOTSTRAP_TENANT_ID=") })) { $envContent += "BOOTSTRAP_TENANT_ID=sovereign-demo-bank" }
if (-not ($envContent | Where-Object { $_.StartsWith("BOOTSTRAP_TENANT_NAME=") })) { $envContent += "BOOTSTRAP_TENANT_NAME=Sovereign Demo Bank (Synthetic)" }
$envContent = $envContent | ForEach-Object {
  if ($_.StartsWith("BOOTSTRAP_TENANT_NAME=")) { "BOOTSTRAP_TENANT_NAME=Sovereign Demo Bank (Synthetic)" }
  else { $_ }
}
# Keep legacy local environment files compatible with the current API email validator.
$replacements = @{
  'admin@sovereigndemo.local' = 'admin@example.com'
  'admin@example.local' = 'admin@example.com'
  'risk.analyst@sovereigndemo.local' = 'risk.analyst@example.com'
  'fraud.analyst@sovereigndemo.local' = 'fraud.analyst@example.com'
  'compliance.officer@sovereigndemo.local' = 'compliance.officer@example.com'
}
foreach ($oldEmail in $replacements.Keys) {
  $envContent = $envContent | ForEach-Object { $_.Replace($oldEmail, $replacements[$oldEmail]) }
}
if (-not ($envContent | Where-Object { $_.StartsWith("BOOTSTRAP_ADMIN_EMAIL=") })) {
  $envContent += 'BOOTSTRAP_ADMIN_EMAIL=admin@example.com'
}
foreach ($keyName in @("DEMO_RISK_PASSWORD", "DEMO_FRAUD_PASSWORD", "DEMO_COMPLIANCE_PASSWORD")) {
  $existingLine = $envContent | Where-Object { $_.StartsWith("$keyName=") } | Select-Object -First 1
  if (-not $existingLine -or $existingLine.Substring($keyName.Length + 1).Length -lt 16) {
    $envContent = $envContent | Where-Object { -not $_.StartsWith("$keyName=") }
    $bytes = New-Object byte[] 16
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($bytes)
    $rng.Dispose()
    $envContent += "$keyName=$(([BitConverter]::ToString($bytes).Replace('-', '')).ToLowerInvariant())"
  }
}
$adminLine = $envContent | Where-Object { $_.StartsWith("BOOTSTRAP_ADMIN_PASSWORD=") } | Select-Object -First 1
if (-not $adminLine -or $adminLine.Substring("BOOTSTRAP_ADMIN_PASSWORD=".Length).Length -lt 16) {
  $envContent = $envContent | Where-Object { -not $_.StartsWith("BOOTSTRAP_ADMIN_PASSWORD=") }
  $bytes = New-Object byte[] 16
  $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
  $rng.GetBytes($bytes)
  $rng.Dispose()
  $envContent += "BOOTSTRAP_ADMIN_PASSWORD=$(([BitConverter]::ToString($bytes).Replace('-', '')).ToLowerInvariant())"
}
Set-Content -Encoding ascii ".env.demo" $envContent

if ($envContent | Where-Object { $_ -like 'SOVEREIGN_AI_VERSION=*' }) {
  $envContent = $envContent -replace '^SOVEREIGN_AI_VERSION=.*', 'SOVEREIGN_AI_VERSION=sha-ea95a7b3a6c3'
} else {
  $envContent += 'SOVEREIGN_AI_VERSION=sha-ea95a7b3a6c3'
}
Set-Content -Encoding ascii ".env.demo" $envContent
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo pull
if ($LASTEXITCODE -ne 0) { throw "Pulling the pinned Docker images failed." }
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml build api frontend
if ($LASTEXITCODE -ne 0) { throw "Building the updated API/frontend images failed." }
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml up -d db
if ($LASTEXITCODE -ne 0) { throw "Starting PostgreSQL failed." }
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
  docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml exec -T db pg_isready -U sovereign -d sovereign *> $null
  if ($LASTEXITCODE -eq 0) { $ready = $true; break }
  Start-Sleep -Seconds 2
}
if (-not $ready) { throw "PostgreSQL did not become ready." }
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml run --rm --no-deps api alembic upgrade head
if ($LASTEXITCODE -ne 0) { throw "Alembic migrations failed." }
docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml run --rm --no-deps api python -m app.scripts.migrate_demo_emails
if ($LASTEXITCODE -ne 0) { throw "Demo account migration failed." }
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
Write-Host "Demo admin: admin@example.com (password stored in .env.demo)"
Write-Host "Risk analyst: risk.analyst@example.com (password stored in .env.demo)"
Write-Host "Fraud analyst: fraud.analyst@example.com (password stored in .env.demo)"
Write-Host "Compliance officer: compliance.officer@example.com (password stored in .env.demo)"
Write-Host "Check seed/model logs with: docker compose --env-file .env.demo -f docker-compose.yml -f docker-compose.demo.yml --profile demo logs -f demo-seed ollama-model-init"
