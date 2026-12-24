-- M4: structured archival catalogue and manuscript/page management.
-- Existing archival_sources and manuscript_pages remain compatible.

CREATE TABLE archival_institutions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL,
    country_code CHAR(2),
    website_uri TEXT,
    notes TEXT,
    created_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (name)
);

CREATE TABLE archival_repositories (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    institution_id BIGINT NOT NULL REFERENCES archival_institutions(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    repository_code TEXT,
    website_uri TEXT,
    notes TEXT,
    created_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (institution_id, name)
);

CREATE TABLE archival_collections (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    repository_id BIGINT NOT NULL REFERENCES archival_repositories(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    collection_code TEXT,
    description TEXT,
    created_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (repository_id, name)
);

CREATE TABLE manuscripts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    collection_id BIGINT NOT NULL REFERENCES archival_collections(id) ON DELETE RESTRICT,
    shelfmark TEXT NOT NULL,
    title TEXT NOT NULL,
    alternate_titles TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    language_codes TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    script_codes TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    dialect_codes TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    date_display TEXT,
    date_not_before INTEGER,
    date_not_after INTEGER,
    origin_place TEXT,
    material TEXT,
    extent_description TEXT,
    catalogue_uri TEXT,
    description TEXT,
    record_status TEXT NOT NULL DEFAULT 'draft'
      CHECK (record_status IN ('draft', 'published', 'withdrawn')),
    created_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    updated_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (collection_id, shelfmark),
    CHECK (date_not_before IS NULL OR date_not_after IS NULL OR date_not_before <= date_not_after)
);

ALTER TABLE archival_sources
    ADD COLUMN IF NOT EXISTS repository_id BIGINT REFERENCES archival_repositories(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS collection_id BIGINT REFERENCES archival_collections(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS manuscript_id BIGINT REFERENCES manuscripts(id) ON DELETE RESTRICT;

ALTER TABLE manuscript_pages
    ADD COLUMN IF NOT EXISTS manuscript_id BIGINT REFERENCES manuscripts(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS folio_label TEXT,
    ADD COLUMN IF NOT EXISTS folio_side TEXT
      CHECK (folio_side IS NULL OR folio_side IN ('recto', 'verso', 'single', 'unknown')),
    ADD COLUMN IF NOT EXISTS sequence_number INTEGER CHECK (sequence_number IS NULL OR sequence_number > 0),
    ADD COLUMN IF NOT EXISTS storage_backend TEXT NOT NULL DEFAULT 'legacy',
    ADD COLUMN IF NOT EXISTS image_bytes BIGINT CHECK (image_bytes IS NULL OR image_bytes > 0),
    ADD COLUMN IF NOT EXISTS original_filename TEXT,
    ADD COLUMN IF NOT EXISTS uploaded_by BIGINT REFERENCES users(id) ON DELETE RESTRICT;

CREATE INDEX archival_repositories_institution_idx ON archival_repositories (institution_id, name);
CREATE INDEX archival_collections_repository_idx ON archival_collections (repository_id, name);
CREATE INDEX manuscripts_collection_shelfmark_idx ON manuscripts (collection_id, shelfmark);
CREATE INDEX manuscripts_status_idx ON manuscripts (record_status, updated_at DESC);
CREATE INDEX manuscript_pages_manuscript_sequence_idx
    ON manuscript_pages (manuscript_id, sequence_number, id)
    WHERE manuscript_id IS NOT NULL;

-- The catalogue API never publishes a manuscript automatically. Existing legacy
-- page visibility remains governed by displayable_manuscript_pages and its license view.

-- Refresh the view after adding columns: PostgreSQL expands p.* at view creation
-- time, so CREATE OR REPLACE is required for the new storage metadata field.
CREATE OR REPLACE VIEW displayable_manuscript_pages AS
SELECT p.*
FROM manuscript_pages AS p
JOIN licenses AS l ON l.id = p.license_id
WHERE p.record_status = 'published'
  AND l.review_status = 'verified'
  AND l.allows_display = TRUE;
