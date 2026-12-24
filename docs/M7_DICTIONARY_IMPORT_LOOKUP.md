# M7 — Dictionary CSV Import and Lookup

## Goal

M7 adds a controlled CSV intake workflow for the Christian Palestinian Aramaic
(CPA) dictionary and improves public lookup. Imported material is stored as
pending editorial work; import never approves or publishes an entry.

## CSV format

Use UTF-8 (a UTF-8 BOM is accepted), comma-delimited CSV, one row per sense.
Repeated rows for the same lemma are grouped into one dictionary entry.

Required columns:

- `lemma`: original Syriac lemma; retained as supplied.
- `language_code`: BCP-47-style language identifier, for example `syc`.
- `dialect_code`: must be `CPA`.
- `gloss`: sense gloss.
- `gloss_language`: language code for the gloss.

Optional columns:

- `normalized_lemma`: lookup key; if omitted, NFC of the original lemma is used.
- `entry_grammatical_note`
- `sense_number`: positive integer; defaults to row order within the lemma.
- `definition`
- `sense_grammatical_note`
- `evidence_note`: bibliographic or page-level evidence reference.

A blank header, duplicate header, unknown column, invalid Unicode, malformed
row, duplicate sense number, or non-CPA dialect is rejected. CSV uploads are
limited to 5 MiB and 5,000 data rows. The import does not scrape remote sources,
execute formulas, infer translations, or alter source content.

## Admin workflow

1. Register a dictionary source with an explicit CPA language scope.
2. Select the source, entry-text license, and sense/definition license in the
   M7 import workspace.
3. Upload a CSV and run **Validate & preview**. This is a dry run; it writes no
   lexical records.
4. Review row/entry/sense counts, sample entries, and the file SHA-256.
5. Commit the import. The database records a batch, source, licenses, checksum,
   row counts, creator, and timestamp. Re-importing the same file for the same
   source is rejected as a duplicate.
6. Imported entries and senses remain pending. Independent expert review and
   verified display rights are still required before public lookup can return
   them.

Entry and sense licenses are recorded separately. The import does not grant
permissions; the selected records must already exist. A source must explicitly
declare `CPA` or `Christian Palestinian Aramaic` in its language scope.

## Lookup

`GET /api/v1/dictionary/entries?q=...` supports:

- `match=exact`: exact normalized lemma.
- `match=prefix`: normalized lemma begins with the query.
- `match=contains`: substring search (default, backwards compatible).

Exact matches rank first, then prefix matches, then other matches. Pagination
remains bounded. Public lookup continues to require a reviewed CPA entry and
verified display permission for the entry, source, and every returned sense.

## Data integrity

- Original `lemma` is not overwritten by lookup normalization.
- NFC is applied only to the separate normalized lookup key.
- No destructive diacritic removal, transliteration, translation, or dialect
  conversion is performed.
- Multiple senses are stored as separate sense records.
- Import batches are traceable by SHA-256 and linked from each imported entry.
- The operation is transactional: a failed insert rolls back the entire batch.
- Audit events record the importing administrator and batch metadata.

## Tests

Run:

```bash
cd backend
python -m pytest -q tests/test_dictionary_import.py tests/test_scholarly_api.py
python -m compileall -q app
```

The fixtures use synthetic dictionary strings only. They do not add a real
lexicon or archival manuscript content to the repository.
