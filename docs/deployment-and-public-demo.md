# Deployment and operational guide

## Current production architecture

Tirs is deployed as separate frontend, API, database, and private object-storage services.

| Layer | Provider | Current resource |
|---|---|---|
| Frontend | Cloudflare Pages | https://tirs-arc.pages.dev/ |
| API | Render | https://tirs-api-z3lj.onrender.com/ |
| Database | Prisma Postgres | Free PostgreSQL service in Frankfurt |
| Manuscript storage | Backblaze B2 | Private bucket: `tirs-manuscripts-private` |
| HTR | Isolated Kraken worker | Not part of the API web process |

The frontend Pages Function forwards same-origin `/api/*` requests to the Render API origin configured by `TIRS_API_ORIGIN`. The proxy maps `/api/health` to FastAPI `/health` and `/api/health/ready` to FastAPI `/health/ready`; other API paths are forwarded without removing the `/api` prefix.

The API service is configured with `TIRS_API_ORIGIN=https://tirs-api-z3lj.onrender.com` on the Pages side. Do not put database or B2 credentials in frontend variables.

## Live health checks

- Frontend: https://tirs-arc.pages.dev/
- API process health: https://tirs-arc.pages.dev/api/health
- API and database readiness: https://tirs-arc.pages.dev/api/health/ready

The readiness endpoint has returned `{"status":"ready","database":"ok"}` during live verification. Recheck it after future infrastructure changes.

Render's current API service uses the free web-service tier. Free instances can sleep after inactivity and may have cold-start delays and monthly usage limits. Do not upgrade to a paid plan or add a payment method for this project.

## PostgreSQL

The API connects to Prisma Postgres using the Render-side `DATABASE_URL`. Ordered SQL migrations are maintained in `backend/migrations/` and are applied through the repository's migration workflow using a direct database connection secret.

- Keep database credentials in the backend host and GitHub Actions secrets only.
- Never commit a connection string or paste it into issues or chat.
- Use the pooled runtime URL for normal API connections and the direct URL for migrations/administrative operations as configured by the deployment.
- Verify `/api/health/ready` after migrations and deployments.

## Private Backblaze B2 object storage

The backend uses the S3-compatible Backblaze B2 adapter. The bucket `tirs-manuscripts-private` is intended to remain private. The API stores opaque object keys and serves authorized content; browser clients must never receive B2 credentials.

Backend-only Render variables:

- `TIRS_STORAGE_BACKEND=b2`
- `TIRS_B2_ENDPOINT_URL`
- `TIRS_B2_REGION`
- `TIRS_B2_BUCKET`
- `TIRS_B2_ACCESS_KEY_ID`
- `TIRS_B2_SECRET_ACCESS_KEY`

The application enforces an 8 GiB aggregate object-storage ceiling and a conservative monthly egress reservation guard. These application safeguards are not a provider billing meter. Monitor provider usage and stop uploads before reaching free-tier limits. Never add a payment method or upgrade the account to continue.

### M14 live diagnostic

A guarded administrator-only endpoint is temporarily enabled for the one-time storage test:

`POST /api/v1/admin/storage/diagnostics`

It creates a synthetic 1×1 PNG, uploads it, reads it back, verifies anonymous access is denied, and deletes it. It does not create manuscript records or use manuscript images.

After the first administrator is active, run the repository PowerShell helper from the project root:

```powershell
.\scripts\test-b2-storage.ps1
```

The helper prompts for the administrator email and password without echoing the password, keeps the access token in memory, calls the diagnostic endpoint, and prints only the diagnostic result. It does not save credentials.

M14 remains open until all four response checks are true:

- `upload`
- `read_back_match`
- `anonymous_access_denied`
- `delete`

After a successful test, remove `TIRS_ENABLE_STORAGE_DIAGNOSTICS` from the Render service environment and wait for the resulting deployment to become live. The endpoint should then return 404. Do not leave the diagnostic feature flag enabled.

## First administrator and account access

Researcher registration creates a pending researcher account. It does not create an administrator.

The first administrator is bootstrapped through the repository's **Bootstrap first administrator** GitHub Actions workflow. This is compatible with the free Render web-service tier, which does not provide Shell access.

1. Add a temporary repository Actions secret named `TIRS_FIRST_ADMIN_PASSWORD` containing a new password of 12–256 characters.
2. Keep the existing `TIRS_DIRECT_DATABASE_URL` repository secret available to Actions.
3. After this workflow is merged to `main`, open **Actions → Bootstrap first administrator → Run workflow** and enter the email of the existing researcher account.
4. Confirm that the workflow succeeds, then immediately delete the temporary `TIRS_FIRST_ADMIN_PASSWORD` secret from repository settings.

The workflow prompts for no password and never writes the secret to logs or source files. If the supplied email belongs to an existing pending researcher account, the CLI promotes that account, activates it, marks its email as verified, and replaces its password with the secret value. If no account exists, it creates the first administrator. The CLI uses a database advisory lock and refuses to run if an administrator already exists.

Until bootstrap succeeds and the user can log in as an administrator, the administrator-only M14 diagnostic cannot be called.

## Corpus and HTR boundary

The web/API deployment does not start Kraken training or inference workers. HTR remains an isolated process.

The repository includes corpus intake validation, image checksum verification, PAGE XML export, manuscript-level split logic, provenance snapshots, a Kraken 7.3.0 training worker, and model evaluation records. These components do not imply that a real CPA training corpus or validated CPA model exists.

A training run requires a non-empty, reviewed corpus with line-level image/transcription alignment and populated train, validation, and held-out test partitions. Training must not begin on synthetic fixtures, generic Syriac text, or unreviewed OCR/transcriptions.

## Operational release checklist

See the [M16 security and production-readiness checklist](security-and-production-readiness.md) for role-boundary, upload-error, backup/restore, and device QA acceptance tests.


- [x] Cloudflare Pages frontend deployed.
- [x] Render FastAPI service deployed.
- [x] Pages same-origin API proxy deployed.
- [x] PostgreSQL connected and live readiness check passed.
- [x] Private Backblaze B2 bucket and backend environment variables configured.
- [x] B2 quota and egress safeguards implemented and covered by automated tests.
- [ ] First administrator bootstrap and login verified on the production database.
- [ ] Live B2 synthetic upload/read/private-access/delete diagnostic passes all checks.
- [ ] Temporary B2 diagnostic feature flag removed and final deployment verified.
- [ ] Authenticated manuscript upload, retrieval, and persistence verified end to end.
- [ ] Operational monitoring, backup, and restore procedures exercised.
- [ ] Real CPA corpus assembled and independently reviewed.
- [ ] HTR training, held-out evaluation, and model validation completed on real corpus data.

Do not describe the system as fully production-qualified or the HTR model as trained/validated until the relevant end-to-end checks above pass.
