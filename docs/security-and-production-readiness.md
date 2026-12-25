# M16 — Security and production-readiness checklist

This checklist separates automated code-level evidence from checks that must
be performed against the live services. Passing unit tests or CI does not
substitute for a production end-to-end test.

## Implemented controls and automated coverage

- Passwords are stored as password hashes; session tokens are stored as SHA-256
  hashes rather than plaintext.
- Sessions expire after 30 minutes and logout revokes the current session.
- Registration creates a pending researcher account; pending accounts cannot
  authenticate. Expert/admin routes use role checks.
- Suspending an account revokes its active sessions. The last active
  administrator cannot be suspended through the admin API.
- The manuscript API rejects invalid image content even when the supplied MIME
  type claims PNG, and rejects uploads above its configured size limit.
- Object keys are opaque and traversal attempts are rejected.
- Manuscript image downloads use private, no-store cache headers and the storage
  backend recorded for the page.
- CI runs backend/PostgreSQL integration tests, production Compose smoke tests,
  frontend build/type checks, and PowerShell script parsing.

Relevant automated tests include `test_manuscript_api.py`,
`test_postgres_integration.py`, `test_storage_diagnostics.py`,
`test_storage_quota.py`, and the production Compose workflow.


- Migration `019_auth_rate_limits.sql` must be applied to PostgreSQL before the
  updated backend is deployed. Use the existing GitHub Actions workflow
  **M13 PostgreSQL migrations** with confirmation `APPLY`; it uses the
  `TIRS_DIRECT_DATABASE_URL` secret and rejects pooled connection URLs.

## Required live acceptance checks

- [ ] Bootstrap the first administrator and verify login/logout on production.
- [ ] Verify researcher, expert, and admin access boundaries using separate accounts.
- [ ] Run the synthetic B2 upload/read-back/anonymous-denial/delete diagnostic.
- [ ] Remove the temporary B2 diagnostic flag and verify the route is disabled.
- [ ] Upload a small test image through the authenticated UI, retrieve it, verify
  its checksum, and confirm it persists after a service restart.
- [ ] Exercise invalid MIME, unsupported image, oversized upload, missing object,
  storage timeout, and database-unavailable responses through the deployed API.
- [ ] Create a PostgreSQL backup, restore it into a separate target, and verify
  schema migration state, expected row counts, and API readiness.
- [ ] Complete manual desktop and mobile checks for navigation, language/RTL,
  manuscript browsing, editor state, forms, and image viewing.
- [ ] Verify monitoring/alert visibility and document the recovery contact path.

## Security gaps that remain open

- Per-email login throttling blocks after 8 attempts per 15 minutes (5-minute cooldown); registration blocks after 3 attempts per hour (15-minute cooldown). Successful login clears its bucket. PostgreSQL integration tests cover these controls. They do not replace edge/IP abuse controls, and live abuse monitoring has not been exercised.
- A production email-delivery and email-verification workflow is not configured.
- Monitoring and alert response have not been exercised.
- A backup/restore runbook is provided, but no real restore exercise is recorded.
- Free hosting is not an availability guarantee. Render Free may sleep and has
  ephemeral filesystem storage; do not store durable files there.

Do not describe the service as production-qualified until the live acceptance
checks above are completed. Keep public registration closed or controlled until
rate limiting, email verification, and abuse monitoring are addressed.
