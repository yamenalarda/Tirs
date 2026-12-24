# M12 — Backend API hosting (free tier only)

## Architecture

- Keep the public frontend on Cloudflare Pages.
- Run the FastAPI/Python 3.12 Docker backend as a Render Free Web Service in Frankfurt.
- Keep PostgreSQL external to the API host. The application uses the separate Prisma Postgres database configured in M13.
- Store manuscript images in the private Backblaze B2 bucket through the S3-compatible adapter implemented in M14. Do not use the Render filesystem for durable uploads.
- Keep the Cloudflare Pages Function as the browser-facing same-origin API proxy. Browser clients call `/api/...` on the Tirs site; the Pages Function forwards requests to the Render API origin.

## Render service configuration

The deployed service is:

- Service name: `tirs-api-z3lj`
- Runtime: Docker
- Plan: Free
- Region: Frankfurt
- Repository: `yamenalarda/Tirs`
- Branch: `main`
- Root directory: `backend`
- Dockerfile: `backend/Dockerfile`
- Docker build context: `backend/`
- Health check: `/health`
- Auto-deploy: After CI checks pass (`checksPass`)
- Persistent disk: none

The `checksPass` setting only works when Render is connected to the repository through a supported Git provider integration and can receive GitHub Checks events. A public repository URL configured as a direct Git source does not by itself establish that integration; Render documents that public Git URL services require manual deployment. If a push produces no Render deploy event despite successful GitHub checks, verify the Git provider connection in Render Account Settings before changing the deployment trigger or creating another service. Keep the CI gate enabled; do not silently bypass it with an unverified manual deployment path.

The root `render.yaml` is the source configuration for the service. Keep its service name, runtime, root directory, Docker paths, health check, and deployment trigger aligned with the deployed service.

## Runtime configuration

The service uses environment variables configured in Render. Secrets must remain in provider secret settings and must never be committed or printed in logs.

- `DATABASE_URL`: pooled PostgreSQL connection used by the running API.
- `TIRS_STORAGE_BACKEND=b2`: selects private Backblaze B2 object storage.
- `TIRS_B2_ENDPOINT_URL`, `TIRS_B2_REGION`, `TIRS_B2_BUCKET`, `TIRS_B2_ACCESS_KEY_ID`, and `TIRS_B2_SECRET_ACCESS_KEY`: private B2 connection settings.
- `PORT`: API listening port, supplied by the service configuration.
- `TIRS_ENABLE_STORAGE_DIAGNOSTICS`: temporary switch for the guarded administrator-only live storage diagnostic. Keep disabled outside the explicit M14 verification window.

Use the direct PostgreSQL connection only for controlled migration and first-administrator bootstrap workflows. Do not replace the runtime pooled `DATABASE_URL` with the direct connection string.

## Health and deployment verification

- `GET /health` is the process liveness endpoint and should return a successful response when the API process is running.
- `GET /health/ready` checks the dependencies required for normal operation, including PostgreSQL.
- Verify both endpoints on the live Render service after a backend deployment.
- Verify the public same-origin proxy at `/api/health` and `/api/health/ready` after a Pages deployment.
- A successful GitHub Actions run alone does not prove that Render deployed the corresponding commit. Confirm the commit SHA and live status in Render's Deploys history before marking a backend release complete.

## Free-tier constraints

Render Free is suitable for development, demonstrations, and low-traffic evaluation, not a production availability guarantee:

- The service spins down after 15 minutes without traffic and can take about a minute to wake.
- Render may restart a free service at any time.
- The filesystem is ephemeral; files written there are not durable.
- Free web services do not support persistent disks or pre-deploy commands.
- Free web services share a 750 instance-hour monthly allowance per workspace.

The API must remain stateless. Store manuscript images in private B2 and application records in PostgreSQL. Never write durable user uploads or database files to the Render filesystem.

## Security and scope

- Keep all credentials in provider secret settings; never commit them.
- Keep the B2 bucket private and serve manuscript images only through authenticated application routes.
- Preserve fail-closed behavior when storage configuration is missing or unavailable.
- Keep B2 quota safeguards enabled; do not raise the project's configured free-tier safety caps without a separate review.
- Do not enable HTR workers or start training as part of backend hosting.
- Before opening public registration, configure rate limiting for registration/login, monitoring, database backups, and a verified email-delivery workflow.
- Do not upgrade the service, workspace, or any dependency to a paid tier. If free limits are reached, stop and review the architecture before incurring costs.

## References

- https://render.com/docs/free
- https://render.com/docs/blueprint-spec
- https://render.com/docs/health-checks
- https://render.com/docs/docker
