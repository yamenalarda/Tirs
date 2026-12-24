# M9 — TEI P5 XML Export

Tirs provides a public TEI P5 XML export for published manuscript records:

`GET /api/v1/manuscripts/{manuscript_id}/tei`

The endpoint returns a downloadable `application/tei+xml` document. The export includes:

- TEI header and manuscript identification metadata (institution/repository, collection, shelfmark, title, language and date when present).
- Page/surface structure and ordered line-level transcription text.
- Available Latin and Arabic transliterations.
- Reading annotations represented as TEI stand-off spans with their status, offsets, exact segment text and note.

## Data integrity and visibility

- Syriac Unicode text is serialized without normalization or rewriting.
- XML escaping is handled by the standard XML serializer.
- Only published manuscript records and pages with current verified display visibility are included.
- Only reviewed transcription revisions whose text has current verified display visibility are included.
- The latest eligible reviewed revision per line is exported.
- The export does not include manuscript image bytes or private object-storage paths.

## Validation

Run from `backend`:

```bash
python -m pytest -q tests/test_tei_export.py tests/test_tei_postgres_integration.py
python -m compileall -q app
```
