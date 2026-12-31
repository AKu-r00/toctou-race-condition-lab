$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker info --format '{{.ServerVersion}}'
if ($LASTEXITCODE -ne 0) { throw 'Ouvrez Docker Desktop et attendez que le moteur Linux soit prêt.' }
docker compose up --build -d --wait
if ($LASTEXITCODE -ne 0) { throw 'Le démarrage a échoué. Consultez docker compose logs.' }
Write-Host 'Boutique NOVA TECH : http://localhost:8000'
