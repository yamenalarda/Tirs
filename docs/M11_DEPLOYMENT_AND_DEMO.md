# M11 — Deployment and public demo readiness

## Goal

Provide a repeatable production-shaped deployment for Tirs without exposing PostgreSQL or private manuscript/HTR storage to the public network. This milestone prepares deployment; it does not create a hosted account, DNS name, TLS certificate, or claim that a public demo is online.

## Architecture

- Nginx serves the compiled Vite frontend and proxies same-origin `/api/` requests to FastAPI.
- FastAPI and PostgreSQL are reachable only on the private Compose network.
- PostgreSQL, manuscript media, and HTR artifacts use persistent named volumes.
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

## Public hosting requirements

Before making the instance public:

1. Put the gateway behind managed HTTPS and enforce HTTPS.
2. Restrict inbound access to the gateway; do not publish database or backend ports.
3. Configure edge rate limits for registration, login, and sensitive endpoints.
4. Configure encrypted database and private-volume backups, retention, restore drills, monitoring, and alerting.
5. Configure secure invitation delivery; elevated-role invitations are currently delivered manually.
6. Review privacy notice, terms, contact details, and public content visibility before opening registration.
7. Keep real manuscript files out of public demo fixtures unless the applicable display and download conditions have been independently checked in application records.

## HTR worker isolation

This production Compose file intentionally does not start Kraken, inference, evaluation, maintenance, or training workers. Deploying the web application does not queue or start training.

## Limitations and acceptance checks

- A successful CI Compose smoke test validates the container topology and internal routes, not a public internet deployment.
- A public URL requires a hosting provider, DNS, HTTPS, and operator-managed secrets.
- Verify the UI, login, role access, manuscript upload, image viewing, reviewed transcription display, and API proxy through the final HTTPS URL.
- Verify persistent volumes survive container recreation and test backup restoration before accepting research material.

## M11 completion criteria

- [ ] Production frontend and backend images build.
- [ ] Fresh PostgreSQL migrations apply in CI.
- [ ] Frontend SPA, gateway health, backend health, and same-origin API proxy pass CI smoke tests.
- [ ] Database and backend are not published on host ports.
- [ ] Frontend and backend automated tests pass.
- [ ] External HTTPS hosting, rate limiting, backups, monitoring, and invitation operations are configured and verified.
- [ ] Final hosted URL is tested end-to-end before it is shared as the live site.
