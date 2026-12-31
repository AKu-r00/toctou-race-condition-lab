$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
$answer=Read-Host 'Supprimer toutes les données fictives RaceLab ? Tapez RESET'
if ($answer -cne 'RESET') { Write-Host 'Annulé'; exit }
docker compose down --volumes
if ($LASTEXITCODE -ne 0) { throw 'Réinitialisation interrompue' }
docker compose up -d --wait
