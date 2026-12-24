# M12 — Backend API hosting (free tier only)

## Architecture decision

- Keep the frontend on Cloudflare Pages.
- Run the existing FastAPI/Python 3.12 Docker backend as a Render **Free Web Service** in Frankfurt.
- Keep PostgreSQL external to the API host. The planned database provider is a separate free-tier decision in M13; configure `DATABASE_URL` only after that milestone.
- Keep manuscript objects in private Cloudflare R2 storage. Until M14 configures R2, the API uses a fail-closed storage adapter and does not write manuscript files to the host's ephemeral filesystem.
- Keep the Pages Function as the browser-facing same-origin API proxy. Set `TIRS_API_ORIGIN` in Cloudflare Pages to the deployed API origin; browser clients continue calling `/api/...` on the Tirs site.

## Free service configuration

The root `render.yaml` defines only a free web service:

- Docker build context: `backend/`
- Dockerfile: `backend/Dockerfile`
- Compute: Render Free (0.1 CPU / 512 MB RAM)
- Region: Frankfurt
- Health check: `/health` (process liveness; does not require the M13 database)
- Storage: no persistent disk; manuscript storage stays disabled
- No paid add-ons, paid compute, or paid workspace features are required.

## Free-tier constraints

Render Free is suitable for development, demonstrations, and low-traffic evaluation, not a production availability guarantee:

- The service spins down after 15 minutes without traffic and can take about a minute to wake.
- Render may restart a free service at any time.
- Free web services have an ephemeral filesystem; files written there are not durable.
- The free tier does not support persistent disks, one-off jobs, or pre-deploy commands.
- Free web services share a 750 instance-hour monthly allowance per workspace.

The API must therefore remain stateless. Do not store manuscript images, user uploads, database files, or other durable data on the service filesystem.

## Environment and deployment

M12 intentionally does not require a database URL, because PostgreSQL is a separate M13 milestone. Until M13 is complete:

- `GET /health` returns `200` when the API process is alive.
- `GET /health/ready` returns `503` because PostgreSQL is not configured.
- Database-backed endpoints return a controlled `503`.
- Manuscript upload/read operations fail closed because `TIRS_STORAGE_BACKEND=disabled`.

After M13 provisions and validates the free PostgreSQL database, add `DATABASE_URL` as a secret in the Render service. Run the ordered SQL migrations through a controlled GitHub Actions migration job using the same secret; do not rely on Render pre-deploy commands, which are unavailable on the Free compute plan.

After the API deploy is healthy, set the Cloudflare Pages production variable `TIRS_API_ORIGIN` to the API's HTTPS origin and redeploy Pages. Verify the public site's `/api/health` proxy, `/api/health/ready`, and representative read/auth endpoints.

## Security and scope

- Keep all credentials in provider secret settings; never commit them.
- Do not enable local manuscript storage on the ephemeral host.
- Do not enable HTR workers or start training as part of M12.
- Before opening public registration, configure rate limiting for registration/login, monitoring, database backups, and a verified email-delivery workflow.
- Do not upgrade the service, workspace, or any dependency to a paid tier. If free limits are reached, stop and ask before changing the architecture or incurring costs.

## References

- https://render.com/docs/free
- https://render.com/docs/blueprint-spec
- https://render.com/docs/health-checks
- https://render.com/docs/docker
