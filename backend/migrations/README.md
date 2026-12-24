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
