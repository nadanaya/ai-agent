# Stops the project-local PostgreSQL dev cluster.
$ErrorActionPreference = 'Stop'
$pgBin   = 'C:\Program Files\PostgreSQL\18\bin'
$dataDir = Join-Path $PSScriptRoot '..\.pgdata' | Resolve-Path
& "$pgBin\pg_ctl.exe" -D "$dataDir" -m fast stop
