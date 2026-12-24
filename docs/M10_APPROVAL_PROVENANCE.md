# M10 — Expert approval provenance and snapshot integrity

M10 strengthens the existing HTR workflow without replacing the M5 dataset,
Kraken training, model registry, or held-out evaluation components.

## Approval event history

Every approval, re-approval, and revocation creates a separate append-only event.
Event rows cannot be updated or deleted by ordinary database operations. A
re-approval is a new event, not a rewrite of the previous decision.

## Exact source binding

An approval stores a SHA-256 digest over the exact reviewed Syriac text and
revision number, reviewed line baseline and polygon, page image SHA-256, page
identity, and the separate page-image and transcription-text license identifiers.
Legacy approvals without this digest are not eligible until an expert explicitly
reconfirms the revision through the approval workflow.

## Dataset snapshot binding

Each new dataset item records the approval event ID and source digest. The
dataset exporter and training worker require the same event and digest to remain
the current active approval. Revocation invalidates dependent snapshots and
queued/running jobs through the existing M5 triggers. Re-approval cannot revive
a previously revoked snapshot.

## Validation

The M10 tests cover deterministic source hashing, sensitivity to text and
geometry changes, and the migration's append-only event contract. CI uses only
synthetic test fixtures. No production model operation is started by this
milestone implementation.
