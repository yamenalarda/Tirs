# M8 — Grounded Translation Candidate Validation

## Endpoint

Experts and administrators can submit a candidate payload for deterministic validation:

`POST /api/v1/expert/translations/validate/{revision_id}?target_language=English`

The request body follows the versioned contract in
[M8_TRANSLATION_REQUEST_CONTRACT.md](M8_TRANSLATION_REQUEST_CONTRACT.md), with
the structured response fields plus `prompt_version`, `target_language`,
and `source_text_sha256`.

## Checks performed

- Exact prompt version, target language, and source snapshot hash.
- Required fields, strict object keys, value types, and certainty values.
- Every source quote is a non-empty, exact contiguous substring of the current immutable transcription.
- Every segment cites at least one evidence item supplied in the request.
- Evidence identifiers exist in the supplied dictionary-sense or reading-annotation context and match the declared type.
- Uncertain segments include an explanatory note.

The validator returns machine-readable error codes and JSON paths. It does not attempt to judge linguistic correctness or decide whether a proposed translation is scholarly sound.

## Execution boundary

Validation is read-only. Candidate payloads are not saved, accepted, or added to the suggestion table. The endpoint does not call a provider, generate text, run inference, or train/fine-tune a model.

## Tests

Run from `backend`:

```bash
python -m pytest -q tests/test_translation_validation.py
python -m compileall -q app
```
