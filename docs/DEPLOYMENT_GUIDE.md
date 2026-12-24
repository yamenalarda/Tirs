# Deployment guide

## Purpose

This guide describes how to deploy Tirs without exposing PostgreSQL or private manuscript storage to the public network. Repository configuration is prepared; a hosted environment is not considered live until the final HTTPS acceptance checks pass.

## Architecture

- Cloudflare Pages serves the compiled web interface. Its Pages Function forwards same-origin `/api/` requests to FastAPI.
- FastAPI and PostgreSQL communicate over a private service network.
- Manuscript images use private Cloudflare R2 object storage in hosted deployments.
- Only the web gateway is publicly reachable. Database and object-storage credentials remain server-side.

## Production configuration

Create a private `.env.production` beside `docker-compose.production.yml`:

```dotenv
POSTGRES_DB=tirs
POSTGRES_USER=tirs
POSTGRES_PASSWORD=<64-character-hex-secret>
TIRS_HTTP_PORT=8080
```

Generate a secret with `openssl rand -hex 32`. Do not commit `.env.production`.

## Local production-stack verification

```bash
docker compose --env-file .env.production -f docker-compose.production.yml config --quiet
docker compose --env-file .env.production -f docker-compose.production.yml build
docker compose --env-file .env.production -f docker-compose.production.yml up -d --wait
docker compose --env-file .env.production -f docker-compose.production.yml ps
curl --fail http://localhost:8080/healthz
curl --fail http://localhost:8080/health
curl --fail http://localhost:8080/api/v1/licenses
```

Apply database migrations:

```bash
docker compose --env-file .env.production -f docker-compose.production.yml exec backend python -m app.migrations
```

Create the first administrator from a trusted server terminal:

```bash
docker compose --env-file .env.production -f docker-compose.production.yml exec backend python -m app.admin_cli create-first-admin admin@example.org
```

The command prompts for a password without echoing it. No default administrator credentials exist.

## Cloudflare Pages

Configure the Pages project:

- Root directory: `frontend`
- Build command: `npm install --no-audit --no-fund && npm run build`
- Build output directory: `dist`
- Production and preview variable: `TIRS_API_ORIGIN`, set to the HTTPS origin of the FastAPI service without a path or API prefix.

The Pages Function at `frontend/functions/api/[[path]].ts` forwards query strings, request bodies, and bearer authorization headers. It keeps browser API requests same-origin.

## Backend and PostgreSQL

Use a container-capable backend host and managed PostgreSQL service. The backend requires:

- Deployment from `backend/Dockerfile`.
- A private `DATABASE_URL`.
- Backend-only storage credentials.
- HTTPS ingress with health check path `/health`.
- One-off migration command: `python -m app.migrations`.
- A private administrative terminal for first-admin creation.

Do not expose PostgreSQL publicly.

## Private manuscript storage

Create a private Cloudflare R2 bucket and a bucket-scoped API token. Configure these variables on the backend only:

- `TIRS_STORAGE_BACKEND=r2`
- `TIRS_R2_ACCOUNT_ID`
- `TIRS_R2_ACCESS_KEY_ID`
- `TIRS_R2_SECRET_ACCESS_KEY`
- `TIRS_R2_BUCKET`

The adapter uses `https://<account-id>.r2.cloudflarestorage.com`, stores objects under server-generated keys, and serves image retrieval through the Tirs API. Never expose the bucket or its credentials to the browser.

## Launch acceptance checklist

- [x] Production frontend and backend images build in CI.
- [x] Fresh PostgreSQL migrations apply in CI.
- [x] Pages build settings and same-origin API proxy are implemented and type-checked.
- [x] Production Compose health and API smoke checks pass in CI.
- [x] Backend/PostgreSQL integration tests and isolated OCR runtime image checks pass in CI.
- [ ] Create the Cloudflare Pages project and connect the repository.
- [ ] Provision the backend host and managed PostgreSQL database.
- [ ] Create the private R2 bucket and backend-only API credentials.
- [ ] Configure HTTPS, DNS, rate limits, backups, monitoring, and restore testing.
- [ ] Create the first administrator securely.
- [ ] Verify login, role access, manuscript upload, image display, deletion, and persistence after a backend redeploy using the final HTTPS URL.

## Background processing

The production Compose configuration does not start OCR, inference, evaluation, or training workers. Deploying the website does not start any model work.

## Public launch condition

Do not announce a live URL until the deployed HTTPS frontend, API proxy, authentication, role access, database persistence, and R2 image lifecycle pass end-to-end checks.
