# M12 — Backend API hosting

## Architecture decision

- Keep the frontend on Cloudflare Pages.
- Run the existing FastAPI/Python 3.12 backend as a Docker web service on Render.
- Use Frankfurt as the initial region to reduce round-trip distance for the current audience.
- Keep PostgreSQL external to this service and configure it through `DATABASE_URL` in the next database milestone.
- Keep manuscript objects in private Cloudflare R2 storage. Until that storage milestone is configured, the deployed API uses a fail-closed storage adapter that returns HTTP 503 for image upload/read operations instead of writing to an ephemeral container filesystem.
- Keep the Pages Function as the browser-facing same-origin API proxy. Set `TIRS_API_ORIGIN` in the Cloudflare Pages project to the deployed API origin; browser clients continue calling `/api/...` on the Tirs site.

## Deployment configuration

The root `render.yaml` defines the API service:

- Docker build context: `backend/`
- Dockerfile: `backend/Dockerfile`
- Health check: `/health/ready` (requires a reachable PostgreSQL database)
- Pre-deploy migration: `python -m app.migrations`
- Automatic deploys only after CI checks pass
- Initial compute: 0.5 CPU / 512 MB, currently listed at US$7/month. Scale up if memory or latency measurements require it.

The service is intentionally not deployable until the external database URL is configured. Manuscript image storage remains disabled in this milestone and is enabled only after the separate R2 storage milestone. Do not point the frontend at an API that has not passed readiness checks.

## Provisioning sequence

1. Connect the Render account and create a Blueprint from this repository after this branch is merged.
2. Supply `DATABASE_URL` from the separately provisioned PostgreSQL service.
3. Keep manuscript storage disabled in the service until the separate R2 milestone is complete.
4. Deploy and verify:
   - `GET /health` returns `200` for process liveness.
   - `GET /health/ready` returns `200` only after PostgreSQL is reachable.
   - `GET /openapi.json` is reachable over HTTPS.
   - Database migrations complete successfully before the new service receives traffic.
5. Copy the service's HTTPS origin into Cloudflare Pages as `TIRS_API_ORIGIN` for the production environment, then redeploy Pages.
6. Verify the public site's `/api/health/ready` proxy and representative read/auth endpoints.

## Operational gates

- Do not use local manuscript storage on Render's ephemeral filesystem. The API remains in fail-closed storage mode until the private R2 storage milestone supplies its credentials.
- Do not enable HTR workers or start training as part of M12.
- Before opening public registration, configure API rate limiting for registration/login, monitoring, database backups, and a verified email-delivery workflow.
- Store all credentials in provider secret settings; never commit them to this repository.
- Do not provision a paid service or incur charges until the account owner confirms the provider connection and deployment.

## Why Render

Render builds directly from the repository's existing Dockerfile, supports paid pre-deploy migration commands, health checks, and Frankfurt hosting. Its current entry paid web tier is listed at US$7/month for 0.5 CPU and 512 MB. The free tier is not selected because it sleeps after inactivity and does not support the paid pre-deploy migration command.

References:
- https://render.com/docs/blueprint-spec
- https://render.com/docs/docker
- https://render.com/docs/health-checks
- https://render.com/docs/regions
- https://render.com/pricing
