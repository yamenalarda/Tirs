-- M3: CPA dictionary editorial workflow.
-- Existing legacy entries remain pending until their dialect, source, and rights
-- have been reviewed. No lexical content is seeded by this migration.

ALTER TABLE dictionary_sources
    ADD COLUMN IF NOT EXISTS language_scope TEXT NOT NULL DEFAULT 'unknown',
    ADD COLUMN IF NOT EXISTS source_type TEXT NOT NULL DEFAULT 'bibliographic';

ALTER TABLE dictionary_entries
    ADD COLUMN IF NOT EXISTS dialect_code TEXT NOT NULL DEFAULT 'unknown',
    ADD COLUMN IF NOT EXISTS entry_status TEXT NOT NULL DEFAULT 'pending',
    ADD COLUMN IF NOT EXISTS submitted_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS reviewed_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ;

ALTER TABLE dictionary_entries
    ADD CONSTRAINT dictionary_entries_status_check
    CHECK (entry_status IN ('pending', 'reviewed', 'rejected'));

ALTER TABLE dictionary_entries
    ADD CONSTRAINT dictionary_entries_review_metadata_check
    CHECK (
      (entry_status = 'reviewed' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
      OR entry_status <> 'reviewed'
    );

CREATE TABLE dictionary_entry_senses (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dictionary_entry_id BIGINT NOT NULL REFERENCES dictionary_entries(id) ON DELETE RESTRICT,
    sense_number INTEGER NOT NULL CHECK (sense_number > 0),
    gloss TEXT NOT NULL,
    gloss_language TEXT NOT NULL,
    definition TEXT,
    grammatical_note TEXT,
    evidence_note TEXT,
    license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    sense_status TEXT NOT NULL DEFAULT 'pending'
      CHECK (sense_status IN ('pending', 'reviewed', 'rejected')),
    reviewed_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dictionary_entry_id, sense_number),
    CHECK (
      (sense_status = 'reviewed' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
      OR sense_status <> 'reviewed'
    )
);

CREATE TABLE dictionary_lemma_variants (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dictionary_entry_id BIGINT NOT NULL REFERENCES dictionary_entries(id) ON DELETE RESTRICT,
    form TEXT NOT NULL,
    normalized_form TEXT NOT NULL,
    form_type TEXT NOT NULL DEFAULT 'variant'
      CHECK (form_type IN ('variant', 'inflected', 'orthographic', 'transliteration')),
    dialect_code TEXT NOT NULL DEFAULT 'unknown',
    license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    review_status TEXT NOT NULL DEFAULT 'pending'
      CHECK (review_status IN ('pending', 'reviewed', 'rejected')),
    reviewed_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (
      (review_status = 'reviewed' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
      OR review_status <> 'reviewed'
    )
);

CREATE INDEX dictionary_entries_status_dialect_idx
    ON dictionary_entries (entry_status, dialect_code, normalized_lemma);
CREATE INDEX dictionary_entry_senses_entry_status_idx
    ON dictionary_entry_senses (dictionary_entry_id, sense_status);
CREATE INDEX dictionary_lemma_variants_normalized_idx
    ON dictionary_lemma_variants (normalized_form);

-- Public dictionary access requires expert review and independently verified
-- display permission for the entry, source, and each published sense/variant.
