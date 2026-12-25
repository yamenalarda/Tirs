# M16 — PostgreSQL backup and restore runbook

## Scope and safety

The PostgreSQL provider's free tier does not replace an independently verified
backup. These PowerShell helpers create a local custom-format dump and verify
its SHA-256 before a restore. They do not upload backups to a third party.

A database dump may contain account email addresses, audit history, catalogue
metadata, and research text. Store it in an encrypted, access-controlled local
location. Never commit it, place it in a public folder, or send it through chat.

## Requirements

- Windows PowerShell 7 or compatible PowerShell.
- PostgreSQL client utilities `pg_dump`, `pg_restore`, and `psql` available on PATH.
- The **direct** PostgreSQL connection URI from the provider dashboard. Do not use
  the pooled runtime URI for backup/restore operations.
- Enough local disk space for the dump.

The scripts prompt for the connection URI as a hidden secure-string input. The
password is passed to PostgreSQL tools through the process environment, not as
a command-line argument, and the environment variables are cleared on exit.
Do not paste the URI into a shell command or save it in a file.

## Create a backup

From the repository root:

```powershell
.\scripts\backup-postgres.ps1
```

The script writes a timestamped custom-format dump under `backups\` and a
sidecar `.manifest.json` containing the database name, timestamp, and SHA-256.
It checks that the dump exists and is non-empty.

Keep at least one backup on a separate encrypted device/location. A dump on the
same disk as the working database is not a disaster-recovery copy.

## Restore to a separate database

Create or select a separate, empty PostgreSQL restore target first. Do not use
the production database as the first restore test.

```powershell
.\scripts\restore-postgres.ps1 -BackupFile .\backups\tirs-postgres-YYYYMMDD-HHMMSS.dump
```

The script requires the sidecar manifest, verifies the SHA-256, checks that
`pg_restore` can read the archive, and asks for an exact confirmation containing
the target database name. It uses `--clean --if-exists`, so matching objects in
the target database are replaced. Review the target host and database carefully.

After restore, verify:
1. `schema_migrations` contains every migration in `backend/migrations/`.
2. Expected row counts and key catalogue records match the backup inventory.
3. `/health/ready` returns HTTP 200 against the restored database.
4. Authentication, role restrictions, audit reads, and manuscript metadata
   queries work.
5. The restore target is not accidentally configured as the live production DB.

## M16 acceptance status

The scripts and procedure provide a repeatable backup/restore path. M16 is not
complete until an operator creates a backup, restores it into a separate target,
and records successful schema, integrity, and application-readiness checks.
No automatic cloud backup or paid storage is configured by this runbook.
