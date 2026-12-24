-- M7: traceable, idempotent dictionary CSV imports.
CREATE TABLE dictionary_import_batches (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES dictionary_sources(id) ON DELETE RESTRICT,
    entry_license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    sense_license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    filename TEXT NOT NULL,
    file_sha256 CHAR(64) NOT NULL CHECK (file_sha256 ~ '^[0-9a-f]{64}$'),
    row_count INTEGER NOT NULL CHECK (row_count > 0),
    entry_count INTEGER NOT NULL CHECK (entry_count > 0),
    sense_count INTEGER NOT NULL CHECK (sense_count >= entry_count),
    created_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_id, file_sha256)
);

ALTER TABLE dictionary_entries
    ADD COLUMN import_batch_id BIGINT
    REFERENCES dictionary_import_batches(id) ON DELETE RESTRICT;

CREATE INDEX dictionary_entries_import_batch_idx
    ON dictionary_entries (import_batch_id)
    WHERE import_batch_id IS NOT NULL;

CREATE INDEX dictionary_entries_cpa_lookup_idx
    ON dictionary_entries (dialect_code, normalized_lemma)
    WHERE entry_status = 'reviewed';

CREATE INDEX dictionary_entry_senses_reviewed_lookup_idx
    ON dictionary_entry_senses (dictionary_entry_id, sense_number)
    WHERE sense_status = 'reviewed';
