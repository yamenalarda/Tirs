[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [string]$BackupFile
)

$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "postgres-tools.ps1")

try {
    $resolvedBackup = (Resolve-Path -LiteralPath $BackupFile).Path
    if ((Get-Item -LiteralPath $resolvedBackup).Length -eq 0) {
        throw "The selected backup file is empty."
    }

    $manifestPath = "$resolvedBackup.manifest.json"
    if (Test-Path -LiteralPath $manifestPath) {
        $manifest = Get-Content -Raw -LiteralPath $manifestPath | ConvertFrom-Json
        $actualHash = (Get-FileHash -Algorithm SHA256 -Path $resolvedBackup).Hash.ToLowerInvariant()
        if ($actualHash -ne $manifest.sha256) {
            throw "Backup SHA-256 does not match its manifest. Restore stopped."
        }
    }
    else {
        throw "The SHA-256 manifest is missing. Use a backup created by backup-postgres.ps1."
    }

    $pg = Set-TirsPostgresEnvironment -Prompt "Paste the DIRECT PostgreSQL URI for the RESTORE TARGET (input is hidden)"
    $pgRestore = Get-Command "pg_restore" -ErrorAction Stop

    $null = & $pgRestore.Source "--list" $resolvedBackup
    if ($LASTEXITCODE -ne 0) { throw "The backup archive could not be read by pg_restore." }

    Write-Warning "Restore writes into database '$($pg.Database)' on host '$($pg.Host)'. Existing matching objects can be dropped and recreated."
    Write-Warning "Prefer a new, empty restore database. Do not point this at the live database unless you deliberately intend to replace its objects."
    $confirmation = Read-Host "Type RESTORE $($pg.Database) to continue"
    if ($confirmation -cne "RESTORE $($pg.Database)") {
        throw "Restore was not confirmed; no database changes were made."
    }

    $arguments = @(
        "--clean", "--if-exists", "--no-owner", "--no-acl", "--exit-on-error",
        "--host=$($pg.Host)", "--port=$($pg.Port)",
        "--username=$($pg.Username)", "--dbname=$($pg.Database)",
        $resolvedBackup
    )
    & $pgRestore.Source @arguments
    if ($LASTEXITCODE -ne 0) { throw "pg_restore failed with exit code $LASTEXITCODE." }
    Write-Host "Restore command completed for database '$($pg.Database)'. Verify migrations, row counts, and application readiness before using the restored database."
}
finally {
    Clear-TirsPostgresEnvironment
}
