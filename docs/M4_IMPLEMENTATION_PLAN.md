# M4 — Manuscript Management & Research Workspace

## Objective

Turn Tirs' existing archival metadata and page records into a normalized, rights-aware manuscript catalog and a research workspace. Preserve compatibility with M1–M3 and keep every stage reviewable in a separate pull request.

## Architecture decisions

- **Storage abstraction:** application code depends on a provider-neutral `StorageBackend` contract, not a vendor SDK.
- **Development adapter:** private local filesystem storage under `TIRS_STORAGE_ROOT`, mounted on a persistent Docker named volume.
- **Future adapters:** institutional storage and S3-compatible/object storage can implement the same contract. No cloud provider is selected or required now.
- **Private by default:** media bytes are never placed in the frontend public directory or served by static file hosting.
- **Rights gate:** each manuscript page keeps its mandatory `license_id`. Media metadata also has its own mandatory rights record. Unknown, pending, or rejected rights never authorize display or download.
- **Compatibility:** existing `archival_sources`, `manuscript_pages`, line geometry, and reviewed-transcription APIs remain intact. New normalized records link to the legacy catalog through optional `archival_source_id` and `manuscript_id`.
- **No fabricated data:** migrations add schema only; no manuscript image, transcription, or invented catalog record is seeded.

## Delivery slices

### M4.1 — Catalog foundation (current)

- Add institutions, collections, and manuscript records with stable identifiers.
- Preserve shelfmarks, language/script metadata, uncertain date ranges, physical descriptions, and catalog provenance.
- Link existing page records to a manuscript and add folio side/sequence metadata.
- Add public read endpoints for published catalog records and rights-filtered page metadata.
- Add admin-only create and publication-status endpoints with audit events.
- Add bilingual manuscript catalog navigation in the frontend.

### M4.2 — Page and image metadata

- Add expert/admin workflows for page metadata and folio ordering.
- Connect each page to a media-object record without exposing object keys.
- Verify MIME type, byte size, checksum, image dimensions, and duplicate detection.
- Keep uploaded media private until rights and integrity checks pass.

### M4.3 — Storage and rights enforcement

- Implement adapters behind `StorageBackend`.
- Add bounded upload/download operations, authorization, quarantine, and integrity verification.
- Permit display only when both page and media rights are verified and explicitly allow display.
- Permit download only when rights explicitly allow download.
- Never enable training from display permission alone.

### M4.4 — Research workspace

- High-resolution page viewer with zoom/pan and folio navigation.
- Line baseline/polygon editor compatible with the existing JSON geometry and future ALTO export.
- Research notes and versioned line-level transcription drafts.
- Clear/uncertain/restored reading states.
- Independent expert review; immutable audit trail.

### M4.5 — Validation and handoff

- PostgreSQL migration/integration tests and authorization tests.
- Storage traversal, checksum, size, content-type, and failure tests.
- Frontend type-check/build and bilingual RTL/LTR checks.
- Rights-negative tests: pending/rejected/no-download/no-training cases.
- Document remaining limitations before M5 HTR integration.

## Current implementation boundary

This branch implements M4.1 plus the provider-neutral storage contract and private persistent local storage configuration. It does **not** yet implement media upload, image delivery, line editing, OCR/HTR, or training. Those capabilities remain disabled until their rights, validation, and review workflows are implemented and tested.
