# (Re)applies the SQL schema and sample seed data to the local ttakjji DB.
# Usage:  pwsh script/db_apply.ps1 [-NoSeed]
param([switch]$NoSeed)
$ErrorActionPreference = 'Stop'
$pgBin   = 'C:\Program Files\PostgreSQL\18\bin'
$sqlDir  = Join-Path $PSScriptRoot '..\sql' | Resolve-Path
$env:PGPASSWORD = if ($env:TTAKJJI_DB_PASSWORD) { $env:TTAKJJI_DB_PASSWORD } else { 'ttakjji_9432' }

$common = @('-h','localhost','-p','5433','-U','ttakjji','-d','ttakjji','-v','ON_ERROR_STOP=1','-q')
$files  = @('app_schema.sql','scoring.sql','schedule_agent.sql')
if (-not $NoSeed) { $files += 'seed_sample.sql' }

foreach ($f in $files) {
    Write-Host "Applying $f ..."
    & "$pgBin\psql.exe" @common -f (Join-Path $sqlDir $f)
    if ($LASTEXITCODE -ne 0) { throw "psql failed on $f" }
}
Write-Host "Done."
