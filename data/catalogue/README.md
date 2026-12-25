# Manuscript catalogue index

This directory defines the manuscript-level index used to organize CPA research
material before line-level corpus preparation. It contains schemas and guidance,
not fabricated manuscript records or archival image payloads.

## Record structure

- One record represents one manuscript or securely identified manuscript fragment.
- The source block records the holding institution, shelfmark, collection, and
  catalogue/bibliographic references.
- Pages are ordered by an explicit sequence and retain the source folio label.
  Recto/verso is represented separately; never infer a side from sequence alone.
- Each page may reference multiple image objects (original, derivative, detail,
  or reference). Every image has a SHA-256 digest, dimensions, media type, and
  opaque private-storage key. Derivatives point back to their source image.
- Text units distinguish original/diplomatic transcription, normalized
  transcription, transliteration, and translation. Derived text links to the
  text it is based on and carries a review state.
- A review record identifies the reviewer and decision. A draft or machine
  suggestion must never be represented as reviewed.

## Validation and curation rules

1. Preserve original image bytes and original scholarly transcription; create
   derivatives as separate records.
2. Verify image signatures, dimensions, SHA-256, and object retrieval before
   marking an image available.
3. Deduplicate by content hash without merging distinct page/image identities.
4. Keep manuscript IDs, page IDs, image IDs, and text IDs stable and unique.
5. Record source folio labels exactly; use sequence only for the platform's
   deterministic ordering.
6. Use `language_code: arc` and an explicit CPA dialect code. Classical Syriac
   and unidentified Syriac-script material must not enter the CPA corpus.
7. Keep the original, diplomatic, normalized, transliteration, and translation
   layers separate. Never overwrite source text during normalization.
8. A translation or transcription is not reviewed unless a reviewer decision
   is recorded.
9. Keep private object keys and all credentials out of public exports.
10. Complete the manual consistency checklist below before exporting line-level
    records to `data/corpus/`.

## Manual consistency checklist

- [ ] Institution, collection, shelfmark, and catalogue reference match the source.
- [ ] Manuscript identity and fragment relationships are supported by catalogue evidence.
- [ ] Page order and folio labels match the source.
- [ ] Recto/verso labels are checked against the source, not guessed.
- [ ] Every image opens, has valid dimensions, and matches its SHA-256 digest.
- [ ] Duplicate image bytes are linked by hash while page identities remain distinct.
- [ ] Language, script, and CPA dialect labels are independently checked.
- [ ] Text layers are correctly typed and linked to their source/revision.
- [ ] Review status and reviewer identity are present where claimed.
- [ ] Uncertain readings remain marked as uncertain and are not silently restored.

## Schema

`manuscript-record.schema.json` defines the machine-readable manuscript record.
The line-level HTR intake remains separately defined in
`../corpus/record.schema.json` and validated by the corpus preparation CLI.

The initial `manuscripts.jsonl` contains source-grounded catalogue metadata for
identified CPA targets only. Its page records intentionally have empty `images`
arrays and transcription placeholders with `status: not_started`; no image bytes
or transcribed content have been fabricated. Verify every folio-to-image mapping
before adding image objects or line-level corpus records.

## Validate the catalogue

From the repository root:

```powershell
python -m app.catalogue_validate validate --manifest data/catalogue/manuscripts.jsonl
```

Run the command from the `backend/` directory (or set `PYTHONPATH=backend`).
It validates each record against the Draft 2020-12 schema, then checks global
identifier uniqueness, page sequence uniqueness per manuscript, image/text
derivation references, and review-state consistency. It reports missing image
mappings and unstarted text layers separately; those counts are not errors for
the initial metadata-only index.
