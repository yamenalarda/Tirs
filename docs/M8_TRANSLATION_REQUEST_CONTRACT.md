# M8 — Grounded Translation Request Contract

## Versioned request envelope

Authenticated experts and administrators can prepare a request payload with:

`GET /api/v1/expert/translations/request/{revision_id}?target_language=English`

The endpoint reuses the reviewed transcription context and returns a versioned
request envelope (`tirs-grounded-translation-v1`) containing the exact source
text and SHA-256 snapshot, linked reviewed CPA dictionary candidates, reading
annotations, fixed scholarly instructions, and a strict structured-output JSON
Schema.

## Output contract

Each proposed segment must include an exact source quote, translated text,
typed evidence references, a qualitative certainty state (`clear` or
`uncertain`), and notes. The schema prohibits invented evidence identifiers,
unsupported corrections, silent normalization, and forced dictionary matches.

## Execution boundary

The endpoint only assembles a deterministic request payload. It does not call
a model provider, execute the prompt, create a translation suggestion, or
perform inference/training. Source text passes through unchanged.

## Validation

Run from `backend`:

```bash
python -m pytest -q tests/test_translation_contract.py
python -m compileall -q app
```
