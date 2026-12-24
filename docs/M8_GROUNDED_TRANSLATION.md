# M8 — Grounded AI Translation Foundation

## Purpose

M8 establishes a traceable scholarly context and review layer for future
Christian Palestinian Aramaic translation work. It does not generate a
translation, call an AI provider, fine-tune a model, or start a training job.

## Context endpoint

Authenticated experts and administrators can request:

`GET /api/v1/expert/translations/context/{revision_id}`

The endpoint returns:

- The exact reviewed Syriac transcription revision.
- A SHA-256 digest of the UTF-8 source text, so downstream work can bind to
  the precise text version.
- Dictionary candidates already linked to the transcription, including their
  lemma, sense, gloss, language, and bibliographic citation.
- Reading annotations with their original character offsets and reading state.
- `generation_performed: false`, making the endpoint's non-generative role
  explicit.

The endpoint does not tokenize text, invent lexical matches, normalize the
source string, or substitute another transcription revision.

## Evidence and review model

Migration `016_m8_grounded_translation.sql` extends translation suggestions
with the source-text digest, creator, and reviewer metadata. The
`translation_suggestion_evidence` table can link a suggestion to exactly one
dictionary entry, dictionary sense, reading annotation, or bibliography
record. Evidence links retain retrieval order and a locator without copying
source passages into the suggestion record.

Experts and administrators can inspect a suggestion and its evidence through
`GET /api/v1/expert/translations/suggestions/{suggestion_id}`, then record
an accept/reject decision through
`POST /api/v1/expert/translations/suggestions/{suggestion_id}/review`.
A reviewer cannot review their own suggestion. Review is blocked if the source
transcription is no longer reviewed or if its text digest has changed.

## Deliberate boundary

This M8 foundation does not include an LLM provider, prompt execution,
translation generation, automatic tokenization, or automatic lexical
alignment. Those require a separately validated generation design and are
not activated by these endpoints. No model training or fine-tuning occurs.

## Validation

Run from `backend`:

```bash
python -m pytest -q tests/test_translation_contract.py
python -m compileall -q app
```

Tests use synthetic strings and schema assertions only.
