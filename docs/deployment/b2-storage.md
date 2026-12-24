# M14 — Private Backblaze B2 storage

## Architecture

- PostgreSQL stores manuscript-page metadata, opaque object keys, the storage backend name, SHA-256 digests, and media metadata.
- Backblaze B2 stores original image bytes in a private bucket.
- FastAPI on Render is the only application component that talks to B2 through its S3-compatible API.
- The browser continues to use same-origin `/api/` routes through Cloudflare Pages. Never expose B2 credentials or bucket URLs to the browser.
- Keep the bucket private. Do not enable public access or issue browser-facing presigned URLs in this milestone.
- Keep the storage abstraction so local development and future providers remain possible.

## Free-only account policy

Backblaze's official signup states **no credit card required**. The published free allowance includes:

- First 10 GB of stored data free.
- Class A, B, and C transactions free.
- Free egress up to 3× average monthly stored data.
- Egress beyond the free allowance can be billed, so this project must remain below the included allowance.

References:
- Signup: https://www.backblaze.com/sign-up/s3
- Pricing: https://www.backblaze.com/cloud-storage/pricing
- S3-compatible setup: https://www.backblaze.com/docs/en/cloud-storage-get-started-with-a-backblaze-integration

**Never add a payment method or upgrade the account.** The application now enforces an 8 GiB aggregate B2 object-storage ceiling. It also reserves monthly image-delivery bytes against a conservative lower-bound estimate: 2× the lowest observed stored-byte total, adjusted for the fraction of the month elapsed since the first stored object. This stays below the published 3× average-storage allowance when the bucket is changed only through this API. The bucket must remain private and must not be modified manually; out-of-band uploads/deletions invalidate the application's estimate. This is an application-side guard, not live provider billing telemetry, so check B2 usage in the provider dashboard periodically. Keep synthetic tests small. Never claim costs are impossible if provider terms change.

## Create the private bucket

1. Create a Backblaze account using the official signup page; no card should be requested.
2. Verify the email and enable B2 Cloud Storage in account settings.
3. Open B2 Cloud Storage → Buckets → Create a Bucket.
4. Use bucket name `tirs-manuscripts-private`.
5. Set bucket privacy to **Private**.
6. Keep Object Lock disabled unless a future retention requirement is explicitly approved.
7. Record the bucket's S3 endpoint and region exactly as displayed. B2 endpoints are region-specific.

Do not create a public bucket. Backblaze documents additional payment-history/card requirements for first-time public buckets; this project does not need public access.

## Create a scoped application key

1. Open B2 Cloud Storage → Application Keys.
2. Create a new application key restricted to `tirs-manuscripts-private`.
3. Grant only Read and Write access.
4. Do not grant access to other buckets or account administration.
5. Copy the key ID and application key securely. The application key is shown only once.

For the S3-compatible API, the key ID is the access key ID and the application key is the secret access key.

## Render environment variables

Add the following to the existing Render web service Environment page:

| Key | Value |
|---|---|
| `TIRS_STORAGE_BACKEND` | `b2` |
| `TIRS_B2_ENDPOINT_URL` | Exact S3 endpoint shown for the bucket, e.g. `https://s3.ca-east-006.backblazeb2.com` |
| `TIRS_B2_REGION` | Region segment from that endpoint, e.g. `ca-east-006` |
| `TIRS_B2_BUCKET` | `tirs-manuscripts-private` |
| `TIRS_B2_ACCESS_KEY_ID` | Scoped application key ID |
| `TIRS_B2_SECRET_ACCESS_KEY` | Scoped application key |

Keep credentials only in Render environment variables. Never commit them or paste them into issues/chat. Do not remove PostgreSQL's `DATABASE_URL`.

After setting variables, wait for Render to deploy. Do not upload real manuscript files until the quota guard and monitoring are in place.

## One-shot live diagnostic

The API exposes a temporary diagnostic route at
`POST /api/v1/admin/storage/diagnostics`. It is disabled by default and
requires an active administrator session. To run it:

1. Temporarily set `TIRS_ENABLE_STORAGE_DIAGNOSTICS=true` in the Render API
   service and wait for the deployment to become live.
2. Sign in as an administrator and send an authenticated POST request to
   `/api/v1/admin/storage/diagnostics`.
3. Confirm the response reports `status: passed` and all four checks are true:
   upload, read-back match, anonymous-access denial, and delete.
4. Immediately remove `TIRS_ENABLE_STORAGE_DIAGNOSTICS` from Render and wait
   for the next deployment. The route then returns 404.
5. The diagnostic uses a deterministic 1x1 synthetic PNG under a temporary
   object key and deletes it in a `finally` cleanup path. It does not create
   manuscript rows or use real manuscript images.

Do not expose an administrator token or put it in repository files, logs, or chat.
If cleanup fails, inspect the backend logs and remove only the diagnostic object
after verifying its exact key in the private bucket.

## Application behavior

- Uploads accept JPEG, PNG, TIFF, and WebP images up to 25 MiB and verify file signatures.
- New pages remain drafts; existing API rules govern display and download.
- Object keys are opaque and generated by the backend. Client-supplied paths are never accepted.
- PostgreSQL records the storage backend for each object. Reads/downloads use that persisted backend name.
- If the database write fails after upload, the API attempts to delete the orphaned object.
- B2 failures return a controlled API error; the service must not fall back to Render's ephemeral filesystem.
- Do not migrate or delete existing objects automatically. Any later migration must preserve keys, hashes, and metadata and be explicitly verified.

## Validation checklist

- [ ] Account created without a payment card; no paid plan or billing method enabled.
- [ ] Private bucket exists.
- [ ] Scoped application key grants Read and Write only for the target bucket.
- [ ] Render contains all six B2 configuration variables.
- [ ] Render deployment is live with `TIRS_STORAGE_BACKEND=b2`.
- [ ] Backend blocks aggregate B2 storage above 8 GiB before uploading an object.
- [ ] Backend reserves each B2 image response against the conservative monthly egress budget before reading the object.
- [ ] Provider dashboard usage is checked periodically; application ledger is not a provider billing meter.
- [ ] Synthetic upload/read/delete round-trip succeeds through the private API path.
- [ ] Database backend name, opaque key, and SHA-256 match the stored object.
- [ ] Public bucket access remains disabled.

M14 is not complete until the free-only safeguards, private bucket, Render configuration, and end-to-end synthetic checks all pass.
