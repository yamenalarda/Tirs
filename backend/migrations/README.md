# Database migrations

Tirs uses ordered SQL migrations in this directory. Migrations are applied explicitly;
the API does not change the database schema automatically at startup.

From the backend container, with `DATABASE_URL` configured:

```bash
python -m app.migrations
```

The runner records applied filenames in `schema_migrations` and skips them on later
runs. Each migration is applied in its own transaction. Back up any database containing
valuable research data before applying a new migration.

The initial schema is deliberately license-aware:

- Manuscript pages require a license record.
- Display and training eligibility require a verified license with the corresponding
  permission explicitly enabled.
- Line geometry stores both a baseline and a polygon.
- Dictionary entries retain source and license references; a word can have multiple
  candidate entries, with at most one selected candidate per token.
- Translation suggestions are marked as unreviewed by default and have explicit
  dictionary-source links.
- Training eligibility requires an expert approval record and a verified page license
  that explicitly permits training.

This migration creates metadata structures only. It does not upload, publish, or train
on manuscript images, and it does not add authenticated manuscript content.

## Migration 002 — read API indexes

`002_read_api_indexes.sql` adds indexes for reviewed transcription lookup,
annotation ordering, and dictionary-candidate retrieval. Existing databases
that already applied migration 001 should run the migration runner again:

```bash
python -m app.migrations
```

## Migration 003 — verified catalogue metadata and bibliography

`003_seed_verified_catalogue_and_bibliography.sql` adds four catalogue
metadata records for Christian Palestinian Aramaic manuscript witnesses listed
by syri.ac, plus a bibliographic record for the 2026 open-access volume
*Christian Palestinian Aramaic. New Perspectives on Language and Texts*.

The four manuscript records are catalogue references only. They do not contain
images, transcriptions, or permission to reproduce the underlying manuscripts.
The CC BY 4.0 license record is scoped only to the named 2026 publication and
does not apply to manuscript images or third-party material. Training permission
is deliberately not enabled.

## Migration 004 — accounts, roles, invitations, and audit

`004_auth_roles_and_audit.sql` adds researcher, expert, and administrator
accounts; active/pending/suspended account states; hashed opaque bearer sessions;
single-use, expiring invitations for expert and administrator accounts; and an
append-only audit event table. It creates no users or credentials.

Public researcher registration creates a pending account. An administrator
must activate it before sign-in is permitted. Elevated roles cannot be selected
through public registration; they are provisioned through an administrator
invitation. Invitation tokens are stored only as SHA-256 hashes and are shown
once in the API response for secure manual delivery.

The first administrator is bootstrapped explicitly from a trusted Codespaces
terminal after applying migration 004:

```bash
docker compose exec backend python -m app.admin_cli create-first-admin admin@example.org
```

The command prompts for the password without echoing it and refuses to create
another first administrator if one already exists. Keep the initial administrator
credentials private and use a strong, unique password.

Passwords are hashed with Argon2id through `pwdlib`. Session tokens are
cryptographically random, stored only as SHA-256 hashes, and expire after 30
minutes. Logout revokes the current session; suspending an account revokes all
its active sessions. The API does not store bearer tokens in the database.

Only administrators can manage account status, issue elevated-role invitations,
or read audit events. Experts do not receive administrator access. Audit events
cannot be updated, deleted, or truncated through ordinary SQL operations.
At the M2 milestone, transcription write/review endpoints were not enabled. M4 adds
versioned manuscript transcription drafts, reading annotations, and independent expert
review without changing the M2 account and authorization model.

**Operational limitation before public production:** configure HTTPS, an
edge/API rate limiter for registration and login, monitoring and backups, and
a verified email-delivery workflow before opening account creation to the
public internet. Invitation delivery is manual in this milestone; share
single-use tokens only through a secure channel.

## Migration 005 — CPA dictionary editorial workflow

`005_cpa_dictionary_workflow.sql` adds explicit language-scope metadata to
dictionary sources, dialect and editorial status to entries, sense-level
definitions with independent license records, and reviewed lemma variants.
Existing entries are retained but default to `unknown` dialect and `pending`
status; they are not silently reclassified as CPA or published.

The API supports administrator-managed pending rights records and dictionary
sources, expert/admin submission of CPA entries, independent expert review,
and public search of reviewed CPA entries only. An entry cannot be approved
by its submitter. Approval requires verified display permission for the entry,
its source, and every sense. Rights records begin with all permissions denied.
No dictionary entries or lexical meanings are seeded by this migration.

A source must explicitly declare `CPA` or `Christian Palestinian Aramaic`
in its language scope before it can be used to submit a CPA entry. Other
Aramaic varieties must remain separately identified. Public search is
read-only; this milestone does not enable bulk imports, scraping, model
training, or automatic lexical inference.

## Migration 006 — manuscript catalogue and private image storage

`006_manuscript_management.sql` adds institutions, repositories, collections,
structured manuscript records, and page-to-manuscript relationships while retaining
the legacy catalogue tables. Manuscript pages require a license record and remain
draft/private until an expert publishes the manuscript after verifying display rights.

The application uses a storage abstraction. The current local adapter stores opaque
object keys outside the public web root; object storage can be added behind the same
interface. Uploads validate image signatures, enforce a 25 MiB limit, and store a
SHA-256 digest. The API does not accept arbitrary filesystem paths or public URLs.

## Migration 007 — private research notes and line review

`007_manuscript_notes_and_line_review.sql` adds private, author-scoped research notes
and line-geometry review metadata. Existing geometry is retained as legacy; new
geometry starts as a draft and is not included in public line reads until independently
reviewed by an expert.

## Migration 008 — transcription review provenance

`008_m4_transcription_review.sql` adds reviewer identity/timestamp to transcription
revisions and annotation authorship. Researchers can submit versioned human
transcription drafts and attach character-range annotations with `clear`, `uncertain`,
or `restored` reading states. Annotation offsets are validated against the exact
Unicode text. Reviewed revisions are immutable and become publicly readable only on
pages whose display rights are currently verified.

Image display and image download are separate permissions. The public image route
requires verified display permission; the download route additionally requires
verified `allows_download = TRUE`. Neither permission implies training or
redistribution permission. HTR and model-training pipelines remain outside M4.

## Migration 009 — rights-gated HTR datasets and model provenance

`009_m5_htr_foundation.sql` adds authenticated expert training-approval provenance,
revocation, immutable dataset snapshots with exact revision/page/license/approval
references and image hashes, HTR model registry metadata, evaluation metrics, and
model/confidence references on generated transcription revisions. It also adds a
separate optional license reference to each transcription revision; legacy revisions
without that text license are not eligible for HTR.

The training eligibility view is deliberately strict: the transcription must be
reviewed; its line geometry must have an explicit expert review; the manuscript page
must be published; both the page-image license and the transcription-text license
must be verified and explicitly allow training; and a current approval linked to an
authenticated expert must exist. Old approval rows without an authenticated reviewer
are held and are not eligible until re-approved through the M5 workflow.

M5 dataset snapshots select only the latest revision for each line. Revisions with
`uncertain` or `restored` reading annotations are excluded from supervised training
until a reviewed transcription policy explicitly handles those categories. Dataset
splits are stable at manuscript level so pages/lines from the same manuscript cannot
leak across train, validation, and test sets.

The optional Kraken 7.3.0 environment is isolated from the FastAPI runtime:
`requirements-htr.txt` and `Dockerfile.htr` are only for dataset export/training.
The exporter produces PAGE XML 2019-07-15 with Syriac Unicode preserved as reviewed.
It re-checks current rights at export time and records a SHA-256 manifest. Exported
images and transcriptions remain private training data; export does not grant
redistribution or public-display rights.

No real manuscript images or transcriptions are included in this migration or seeded
into the repository. The migration creates provenance structures only.

## Migration 010 — independent HTR model validation

`010_m5_htr_model_validation.sql` adds the identity, timestamp, and required
scholarly rationale for an administrator's model-validation decision. A model
cannot enter the `validated` state without this provenance. Validation provenance
is retained if a model is later revoked because its training rights are withdrawn.

## Migration 011 — processing rights and private HTR inference

`011_m5_htr_inference.sql` adds a separate `allows_processing` permission,
private model artifact keys, and a durable inference job queue. Existing licenses
default to no processing permission. Rights revocation invalidates queued/running
jobs. The worker re-checks rights before committing any unreviewed HTR revisions.

The M5 phase 3 inference worker also requires a separate verified page license
with `allows_processing = TRUE`. This permission does not imply display,
download, redistribution, or training rights. Public transcription text is
independently gated by its own verified license with `allows_display = TRUE`.

The expert HTR workspace uses authenticated read-only listings for dataset
snapshots and pages whose processing permission is verified. It does not grant
or change rights; rights remain managed through the reviewed license workflow.

## Migration 012 — raw HTR confidence provenance

`012_m5_htr_confidence_provenance.sql` stores Kraken's raw decoder-output
confidence values and character-cut geometry separately from the mean confidence
summary. These values are not calibrated probabilities and are not automatically
mapped to Unicode code points. They must not be interpreted as scholarly certainty.

## Migration 013 — private HTR recognition training jobs

`013_m5_htr_training_jobs.sql` adds a durable training queue tied to an exported
dataset snapshot. Revoking the source snapshot revokes queued/running jobs. The
trainer checks current training eligibility before and after training, uses only
train/validation splits for fitting, and registers any resulting model as a
private candidate requiring independent evaluation and validation.

## Migration 014 — server-verified held-out HTR evaluation

`014_m5_htr_verified_evaluation.sql` adds a durable evaluation queue. The
isolated evaluator verifies the model artifact and immutable dataset manifest,
re-checks training eligibility, rejects manuscript overlap with the model's
training/validation data, and evaluates only the held-out test split. It computes
CER/WER from Kraken predictions against the exact reviewed PAGE XML Unicode
without implicit normalization. The private JSON report is SHA-256 protected.
Manual metric submission is disabled for model validation; only a server-run
evaluation can satisfy the validation gate.

## Migration 015 — M7 dictionary CSV imports

`015_m7_dictionary_csv_import.sql` records each committed dictionary CSV
batch with its source, separate entry and sense licenses, SHA-256, row/entry/
sense counts, importing administrator, and timestamp. Imported entries retain
a reference to their batch. Unique source/checksum pairs prevent accidental
re-imports. The migration also adds focused lookup indexes. It creates no
lexical entries or sample corpus data.

## Migration 016 — M8 grounded translation foundation

`016_m8_grounded_translation.sql` adds source-text digests and reviewer
provenance to translation suggestions, plus a normalized evidence-link table
for dictionary entries, dictionary senses, reading annotations, and
bibliography records. Evidence rows point to existing records; they do not
copy source passages. The migration creates no translations and starts no
model operation.

## M9 — TEI P5 export

M9 adds a read-only TEI P5 XML export endpoint. It serializes published manuscript
catalogue metadata, pages, eligible reviewed transcription revisions, transliterations,
and reading annotations. The endpoint re-checks current display visibility for manuscript
pages and transcription text at export time. No schema migration is required; existing
records are not modified.


## Migration 017 — M10 immutable approval provenance

`017_m10_immutable_training_approval_provenance.sql` records every approval,
re-approval, and revocation as an append-only event. Each active approval is bound
to a SHA-256 digest of the exact reviewed Syriac revision, revision number, line
baseline and polygon, page image hash, and the separate page/text license IDs.
Dataset snapshot items retain the exact approval-event ID and source digest.
Export and training workers re-check those exact values against the current
eligibility view; a re-approval creates a new event and cannot silently revive
an older snapshot.

## Migration 019 — M16 authentication rate limits

`019_auth_rate_limits.sql` adds a bounded table keyed by a scope and a
SHA-256 digest of the normalized email subject. Login is throttled after eight
attempts in fifteen minutes with a five-minute cooldown; registration is
throttled after three attempts in one hour with a fifteen-minute cooldown.
Successful login clears its bucket. Stale buckets are pruned after seven days.
Raw email addresses are not stored in this table.
