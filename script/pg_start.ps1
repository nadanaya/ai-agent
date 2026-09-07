# Starts the project-local PostgreSQL dev cluster (port 5433).
# Data dir: <repo>/.pgdata  |  DB: ttakjji  |  role: ttakjji
$ErrorActionPreference = 'Stop'
$pgBin   = 'C:\Program Files\PostgreSQL\18\bin'
$dataDir = Join-Path $PSScriptRoot '..\.pgdata' | Resolve-Path
$log     = Join-Path $dataDir 'logfile'

& "$pgBin\pg_ctl.exe" -D "$dataDir" status *> $null
if ($LASTEXITCODE -eq 0) {
    Write-Host "PostgreSQL dev cluster already running (port 5433)."
    exit 0
}

& "$pgBin\pg_ctl.exe" -D "$dataDir" -l "$log" start
Write-Host "Started. Connect: postgresql://ttakjji:<pw>@localhost:5433/ttakjji"
