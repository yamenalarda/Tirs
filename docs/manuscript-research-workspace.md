# M4 Completion — Manuscript Research Workspace

This document records the completed M4 scope on the `m4/research-editor-completion`
branch. It does not declare M5 HTR or model training complete.

## Manuscript catalogue and storage

- Institutions, repositories, collections, manuscripts, and folio/page metadata.
- A storage-backend interface with a private local implementation and opaque object keys.
- Image signature validation, a 25 MiB upload ceiling, SHA-256 integrity hashes, and path traversal protection.
- Uploads remain private drafts. An expert/admin can publish only when every page has a verified license with display permission.
- Image display and image download are distinct: the image route requires verified display permission; the download route additionally requires `allows_download = true`.

## Visual page and line editor

- Researchers can view permitted manuscript page images and draw line regions by dragging over the image.
- Baseline and polygon coordinates are recorded in the source image's pixel coordinate system.
- Authors can revise draft/rejected geometry. Reviewed geometry is immutable through the research update endpoint.
- New line geometry remains draft until an expert/admin independently reviews it.
- Public line reads exclude draft/rejected geometry.

## Versioned transcription and reading states

- Researchers, experts, and admins can submit human transcription revisions for reviewed/legacy line geometry.
- Each submission creates a new immutable revision number rather than overwriting previous text.
- Arabic and Latin transliteration fields are supported.
- Character-range annotations support `clear`, `uncertain`, and `restored` states.
- Annotation offsets are checked against the exact Unicode text and the submitted segment must match the selected range.
- Reviewed revisions are immutable and publicly visible only when attached to a page with verified display rights and reviewed line geometry.
- A reviewer cannot approve their own revision. Review actions record reviewer identity, timestamp, and an audit event.

## Research notes

- Research notes remain private to their author and are audit logged.
- Note categories include research, codicology, palaeography, rights, and questions.

## API additions

- `POST /api/v1/research/lines/{line_id}/transcriptions`
- `GET /api/v1/research/lines/{line_id}/transcriptions`
- `POST /api/v1/research/transcriptions/{revision_id}/annotations`
- `GET /api/v1/research/transcriptions/{revision_id}/annotations`
- `POST /api/v1/expert/transcriptions/{revision_id}/review`
- `PUT /api/v1/research/pages/{page_id}/lines/{line_id}`
- `GET /api/v1/manuscript-pages/{page_id}/download`

## Explicitly outside M4

- Kraken/HTR model integration, training, and inference remain M5.
- No manuscript images, transcriptions, or fabricated archival records are seeded.
- Uploading or displaying an image does not grant redistribution or training rights.
- At the original M4 completion point, the storage abstraction shipped with private local storage. The later M14 implementation adds the private Backblaze B2 adapter and quota safeguards; see [Private Backblaze B2 storage](deployment/b2-storage.md) for the current deployment architecture and operational limits.
- High-resolution tiled image streaming is not implemented; the current viewer supports the stored image and interactive overlay.
