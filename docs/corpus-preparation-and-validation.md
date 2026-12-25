# M6 — Corpus Acquisition, Preparation, and Curation

## Goal

M6 establishes a reproducible path from locally obtained research materials to a
validated, versioned corpus package. It does not run model training, inference,
fine-tuning, or model evaluation.

## Upstream manuscript catalogue (M17)

Before creating line-level HTR records, catalogue each physical manuscript or
fragment in `data/catalogue/manuscripts.jsonl`. This manuscript-level index
preserves institution/shelfmark identity, folio labels and order, CPA text-layer
identity, image-object provenance, and separate transcription/translation
review states. Validate it from the backend directory:

```powershell
python -m pip install -r requirements-dev.txt
python -m app.catalogue_validate validate --manifest ../data/catalogue/manuscripts.jsonl
```

The initial catalogue seed contains metadata for five identified CPA targets
and 55 folio/page references. Its image arrays are intentionally empty and all
transcription placeholders are `not_started`; these are not corpus examples.
Add image objects only after the corresponding source image is actually
uploaded, retrieved, checksummed, and mapped to the correct folio and text
layer. Add line-level records only after line geometry and transcription are
reviewed. The M6 validator then checks the local image bytes and line-level
manifest before producing a dataset package.

## Scope

1. Define a line-level JSONL intake format connecting each transcription line to
   its source, manuscript, page, image, and reviewed geometry.
2. Validate required metadata, identifiers, Syriac Unicode, image signatures,
   SHA-256 checksums, and geometry.
3. Prevent path traversal and inconsistent image mappings.
4. Deduplicate image payloads by SHA-256 while preserving record-level references.
5. Preserve the original Syriac text and store a separate NFC-normalized derivative.
6. Keep manuscript-level data splits deterministic and disjoint. A corpus with
   fewer than three manuscripts remains explicitly unassigned rather than
   manufacturing train/validation/test coverage.
7. Emit a machine-readable summary and checksummed dataset manifest.

## Intake format

Each non-empty JSONL row represents one manuscript line. Required fields:

- `record_id`, `source_id`, `manuscript_id`, `page_id`, `line_id`
- `line_number`, `image_path`, `image_sha256`, `text_syriac`, and `dialect_code`
- `dialect_code` must explicitly be `cpa` or `christian-palestinian-aramaic`; missing or other dialect labels are rejected. This prevents Classical Syriac and unrelated Syriac-script material from entering the CPA corpus.
- `baseline` and `polygon` as arrays of non-negative `[x, y]` coordinates

Optional descriptive fields include page label, language, script, date label,
source reference, transliteration, translation, and annotation notes.
Unknown fields are rejected to make schema changes explicit.

Image paths are relative to the supplied asset root. The validator resolves paths
before access and rejects paths that escape that root. Supported image signatures
are JPEG, PNG, TIFF, and WebP. The SHA-256 in each row must match the actual file.

## Text handling

- UTF-8 input is required.
- Syriac Unicode is retained without destructive cleanup.
- The original transcription is copied to `text_syriac_original`.
- NFC is written separately as `text_syriac_nfc`; it never replaces the original.
- The code does not transliterate, translate, infer missing characters, or silently
  remove diacritics and punctuation.

## Prepared package

The `prepare` command creates:

- `records.jsonl`: validated line records, image references, and split labels.
- `images/`: content-addressed image copies, deduplicated by SHA-256.
- `dataset-manifest.json`: counts, split summary, metadata coverage, and policies.
- `dataset-manifest.sha256`: checksum of the manifest.
- `README.txt`: package scope and non-training notice.

The package is built in a sibling staging directory and moved into place only
after preparation succeeds. Existing non-empty output directories are never
overwritten.

## Commands

From the backend directory:

```bash
python -m app.corpus_prepare validate --manifest /path/intake.jsonl --assets /path/assets
python -m app.corpus_prepare prepare --manifest /path/intake.jsonl --assets /path/assets --output /path/prepared --seed tirs-m6-v1
```

## Validation

Run:

```bash
pytest -q tests/test_corpus_prepare.py
python -m compileall -q app/corpus_prepare.py
```

The tests use synthetic image fixtures and synthetic Syriac strings only. They
cover Unicode preservation, duplicate identifiers, path traversal, checksum
mismatch, page/image consistency, deterministic split assignment, small-corpus
handling, image deduplication, and safe output behavior.

## Exit criteria

- Intake schema and CLI are implemented.
- Invalid or inconsistent rows fail with actionable errors.
- Identical image bytes are stored once in a prepared package.
- Original Syriac text remains unchanged.
- Manuscript-level splits are deterministic and disjoint.
- A checksummed package can be generated without starting any model job.
- Backend test suite and frontend build pass in CI.
