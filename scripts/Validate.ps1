$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop doit être démarré et accessible depuis ce PowerShell.' }
docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'Configuration Compose invalide.' }
docker compose up --build -d --wait
if ($LASTEXITCODE -ne 0) { docker compose logs --tail 50; throw 'Le démarrage des services a échoué.' }
docker compose --profile test run --rm --build tests
if ($LASTEXITCODE -ne 0) { throw 'Échec des tests PostgreSQL. Voir test-results/junit.xml.' }
Write-Host 'Suite PostgreSQL terminée avec succès. Rapport : test-results/junit.xml'
Write-Host 'Boutique NOVA TECH : http://localhost:8000'
