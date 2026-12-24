# M11 — Deployment and public demo readiness

## Goal

Provide a repeatable production-shaped deployment for Tirs without exposing PostgreSQL or private manuscript/HTR storage to the public network. This milestone prepares deployment; it does not create a hosted account, DNS name, TLS certificate, or claim that a public demo is online.

## Architecture

- Nginx serves the compiled Vite frontend and proxies same-origin `/api/` requests to FastAPI in the Compose deployment. For Cloudflare Pages, `frontend/functions/api/[[path]].ts` provides the same-origin API proxy to a separately hosted FastAPI origin.
- FastAPI and PostgreSQL are reachable only on the private Compose network.
- PostgreSQL and HTR artifacts use persistent named volumes in the Compose deployment. Manuscript images can use the local private volume or the Cloudflare R2 object-storage adapter.
- Only the frontend gateway publishes a host port.
- The development Compose stack remains unchanged.

## Required configuration

Create a private `.env.production` beside `docker-compose.production.yml`:

```dotenv
POSTGRES_DB=tirs
POSTGRES_USER=tirs
POSTGRES_PASSWORD=<64-character-hex-secret>
TIRS_HTTP_PORT=8080
```

Generate the password with `openssl rand -hex 32`. Use the hexadecimal output exactly; this avoids reserved URL characters in the PostgreSQL connection URI. Do not commit `.env.production`.

## Build and start

```bash
docker compose --env-file .env.production -f docker-compose.production.yml config --quiet
docker compose --env-file .env.production -f docker-compose.production.yml build
docker compose --env-file .env.production -f docker-compose.production.yml up -d --wait
```

Check health and the same-origin API proxy:

```bash
docker compose --env-file .env.production -f docker-compose.production.yml ps
curl --fail http://localhost:8080/healthz
curl --fail http://localhost:8080/health
curl --fail http://localhost:8080/api/v1/licenses
```

Apply migrations explicitly:

```bash
docker compose --env-file .env.production -f docker-compose.production.yml exec backend python -m app.migrations
```

Bootstrap the first administrator only from a trusted server terminal:

```bash
docker compose --env-file .env.production -f docker-compose.production.yml exec backend python -m app.admin_cli create-first-admin admin@example.org
```

The command prompts for the password without echoing it. No default administrator credentials exist.

## Cloudflare Pages frontend

Configure the Pages project with:

- **Root directory:** `frontend`
- **Build command:** `npm install --no-audit --no-fund && npm run build`
- **Build output directory:** `dist`
- **Production and preview variable:** `TIRS_API_ORIGIN`, the HTTPS origin of the separately hosted FastAPI service (for example, `https://api.example.org`, with no path or trailing API prefix).

The Pages Function at `frontend/functions/api/[[path]].ts` forwards API requests, including query strings, request bodies, and bearer authorization headers. It keeps browser requests same-origin. The API service needs its own PostgreSQL database, secrets, HTTPS, backups, and monitoring.

Do not put database credentials or R2 secrets in Pages variables. Configure `TIRS_API_ORIGIN` separately for production and preview environments. This repository prepares the Pages integration; it does not create a Cloudflare project or deploy a public URL.

## Backend and PostgreSQL hosting

Use a separate container-capable backend host and managed PostgreSQL service. The backend must support:

- Docker image deployment from `backend/Dockerfile` (or an equivalent build from `backend`).
- A private `DATABASE_URL` secret.
- Backend-only storage secrets and persistent service configuration.
- HTTPS ingress to FastAPI, with health check path `/health`.
- One-off migration command: `python -m app.migrations`.
- A private administrative terminal for `python -m app.admin_cli create-first-admin <email>`.

Keep the backend origin stable; set that origin as `TIRS_API_ORIGIN` in Pages. Do not expose PostgreSQL publicly.

## Cloudflare R2 manuscript storage

Create a private R2 bucket and an API token scoped to that bucket. Configure these **backend-only** variables on the API host:

- `TIRS_STORAGE_BACKEND=r2`
- `TIRS_R2_ACCOUNT_ID`
- `TIRS_R2_ACCESS_KEY_ID`
- `TIRS_R2_SECRET_ACCESS_KEY`
- `TIRS_R2_BUCKET`

The adapter uses the account endpoint `https://<account-id>.r2.cloudflarestorage.com`, stores objects under opaque server-generated keys, and never exposes the bucket publicly. Keep the bucket private. Image retrieval remains behind the Tirs API.

Before accepting manuscript images, verify upload, image display, permitted download, deletion after failed database writes, and persistence after an API redeploy.

## Public hosting acceptance checklist

- [x] Production frontend and backend images build in CI.
- [x] Fresh PostgreSQL migrations apply in CI.
- [x] Cloudflare Pages build settings and same-origin API proxy are implemented and type-checked.
- [x] Frontend SPA, gateway health, backend health, and same-origin API proxy pass production Compose CI smoke tests.
- [x] Database and backend are not published on host ports in the production Compose topology.
- [x] Backend/PostgreSQL tests and isolated Kraken image/CLI checks pass in CI.
- [ ] Create the Cloudflare Pages project and connect the repository.
- [ ] Provision the separate backend host and managed PostgreSQL database.
- [ ] Create the private R2 bucket and backend-only API credentials.
- [ ] Configure HTTPS, DNS, rate limits, backups, monitoring, and restore testing.
- [ ] Bootstrap the first administrator securely.
- [ ] Verify login, role access, manuscript upload, image display, and persistent storage through the final HTTPS URL.

## HTR worker isolation

The production Compose file intentionally does not start Kraken, inference, evaluation, maintenance, or training workers. Deploying the web application does not queue or start training.

## Final release condition

Do not share a URL as the live site until the deployed HTTPS frontend, API proxy, authentication, role access, database persistence, and R2 image lifecycle have passed end-to-end checks.
