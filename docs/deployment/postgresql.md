# M13 — PostgreSQL hosting

## Provider and region

Use Prisma Postgres Free as the standalone PostgreSQL provider for Tirs.

- Plan: Free, $0/month, no credit card required.
- Region: Frankfurt (`eu-central-1`), matching the Render API service region.
- Included capacity: 2 GB database storage and 200,000 operations per month.
- The Free plan has a fixed $0 spend limit; do not upgrade or enable paid usage.
- Keep manuscript image and document objects out of PostgreSQL. Database rows hold catalogue metadata, accounts, research records, and object keys only.

Prisma Postgres is a standard PostgreSQL service and works with the existing psycopg 3 backend. Select Frankfurt when creating the database; the region cannot be changed later without creating another database and migrating data.

## Create the database

1. Open [Prisma Postgres](https://console.prisma.io/) and create a free account.
2. Create a PostgreSQL database on the Free plan.
3. Select **Frankfurt — eu-central-1**.
4. Confirm the plan is Free and the displayed monthly price is $0 before creating it.
5. Open **Connect** and generate both connection strings. Keep the strings private.

The provider supplies two connection strings:

- **Pooled** host: `pooled.db.prisma.io` — use for API runtime traffic.
- **Direct** host: `db.prisma.io` — use for migrations and database administration.

Both use port 5432 and require `sslmode=require`.

## Configure the API runtime

In the Render service [environment settings](https://dashboard.render.com/web/srv-dcmm2qmi0phs738vsebg):

- Add `DATABASE_URL` with the **pooled** Prisma connection string.
- Save and deploy the service.
- Do not put either connection string in frontend variables, source files, or commits.

The API uses psycopg with automatic prepared statements disabled because the provider's pooled endpoint uses transaction-mode pooling. This preserves compatibility when backend requests move between PostgreSQL sessions.

## Configure the migration secret

In the GitHub repository [Actions secrets](https://github.com/yamenalarda/Tirs/settings/secrets/actions):

- Create the repository secret `TIRS_DIRECT_DATABASE_URL`.
- Set its value to the **direct** Prisma connection string.

The migration workflow deliberately uses the direct connection. It does not run on every deployment.

## Apply the existing schema

After both connection settings are in place:

1. Open the repository's **Actions** tab.
2. Select **M13 PostgreSQL migrations**.
3. Choose **Run workflow** on `main`.
4. Enter `APPLY` in the confirmation field.
5. Start the workflow and inspect its output.

The runner applies existing SQL migrations in filename order, records each applied filename in `schema_migrations`, and skips migrations already recorded. Each migration runs in its own transaction. Re-running the workflow is safe for migrations already applied.

## Verification

After the migration workflow succeeds:

- Render `/health/ready` should return HTTP 200 with `{"status":"ready","database":"ok"}`.
- The public Pages proxy `/api/health/ready` should return the same result.
- Read-only API routes should connect through the pooled `DATABASE_URL`.
- Confirm the schema migration ledger contains all current migration filenames.

Before the database is provisioned, readiness returning HTTP 503 is expected. The API liveness route `/health` remains independent of database readiness.

## Free-tier guardrails

- Keep the database on Free; do not upgrade, enable paid usage, or attach paid add-ons.
- Monitor the 2 GB storage and 200,000 monthly operation allowances.
- If a free allowance is exhausted, stop database-backed operations and review the data/usage rather than enabling paid usage.
- Keep periodic logical exports outside the database. The Free plan does not include daily backups.
- PostgreSQL is for structured records. File storage is a separate milestone and must not be replaced with database blobs.
