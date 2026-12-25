[CmdletBinding()]
param(
    [string]$OutputDirectory = (Join-Path (Get-Location) "backups")
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "postgres-tools.ps1")

try {
    $pg = Set-TirsPostgresEnvironment -Prompt "Paste the DIRECT PostgreSQL connection URI (input is hidden)"
    $pgDump = Get-Command "pg_dump" -ErrorAction Stop
    New-Item -ItemType Directory -Force -Path $OutputDirectory | Out-Null

    $stamp = [DateTime]::UtcNow.ToString("yyyyMMdd-HHmmss")
    $backupFile = Join-Path $OutputDirectory "tirs-postgres-$stamp.dump"
    $arguments = @(
        "--format=custom", "--no-owner", "--no-acl",
        "--host=$($pg.Host)", "--port=$($pg.Port)",
        "--username=$($pg.Username)", "--dbname=$($pg.Database)",
        "--file=$backupFile"
    )
    & $pgDump.Source @arguments
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE." }
    if (-not (Test-Path $backupFile) -or (Get-Item $backupFile).Length -eq 0) {
        throw "pg_dump did not create a non-empty backup."
    }

    $hash = (Get-FileHash -Algorithm SHA256 -Path $backupFile).Hash.ToLowerInvariant()
    $manifest = [ordered]@{
        created_utc = [DateTime]::UtcNow.ToString("o")
        database = $pg.Database
        format = "postgres-custom"
        file = [IO.Path]::GetFileName($backupFile)
        sha256 = $hash
    }
    $manifest | ConvertTo-Json | Set-Content -Encoding utf8 "$backupFile.manifest.json"
    Write-Host "Backup created: $backupFile"
    Write-Host "SHA-256: $hash"
    Write-Warning "This file may contain account and research data. Keep it private and outside public/shared folders."
}
finally {
    Clear-TirsPostgresEnvironment
}
