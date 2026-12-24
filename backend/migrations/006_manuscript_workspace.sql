-- M4: normalized manuscript catalog and provider-neutral media metadata.
-- Existing archival_sources and manuscript_pages remain compatible.
-- No manuscript images or unlicensed content are seeded by this migration.

CREATE TABLE institutions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    country_code CHAR(2),
    website_uri TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (country_code IS NULL OR country_code ~ '^[A-Z]{2}$')
);

CREATE TABLE manuscript_collections (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    institution_id BIGINT NOT NULL REFERENCES institutions(id) ON DELETE RESTRICT,
    name TEXT NOT NULL,
    shelfmark_prefix TEXT,
    catalog_uri TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (institution_id, name)
);

CREATE TABLE manuscripts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    collection_id BIGINT NOT NULL REFERENCES manuscript_collections(id) ON DELETE RESTRICT,
    archival_source_id BIGINT UNIQUE REFERENCES archival_sources(id) ON DELETE RESTRICT,
    shelfmark TEXT NOT NULL,
    title TEXT NOT NULL,
    language_codes TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    script_description TEXT,
    date_display TEXT,
    date_earliest DATE,
    date_latest DATE,
    physical_description TEXT,
    catalog_uri TEXT,
    record_status TEXT NOT NULL DEFAULT 'draft'
      CHECK (record_status IN ('draft', 'published', 'withdrawn')),
    created_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (collection_id, shelfmark),
    CHECK (date_earliest IS NULL OR date_latest IS NULL OR date_earliest <= date_latest)
);

CREATE TABLE manuscript_media_objects (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider TEXT NOT NULL CHECK (
      provider IN ('local', 's3_compatible', 'azure_blob', 'institutional')
    ),
    object_key TEXT NOT NULL,
    sha256 CHAR(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    media_type TEXT NOT NULL,
    byte_size BIGINT NOT NULL CHECK (byte_size > 0),
    license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    object_status TEXT NOT NULL DEFAULT 'quarantined'
      CHECK (object_status IN ('quarantined', 'available', 'deleted')),
    created_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (provider, object_key)
);

ALTER TABLE manuscript_pages
    ADD COLUMN manuscript_id BIGINT REFERENCES manuscripts(id) ON DELETE RESTRICT,
    ADD COLUMN folio_label TEXT,
    ADD COLUMN folio_side TEXT NOT NULL DEFAULT 'unknown'
      CHECK (folio_side IN ('recto', 'verso', 'unknown')),
    ADD COLUMN sequence_number INTEGER CHECK (sequence_number IS NULL OR sequence_number > 0),
    ADD COLUMN media_object_id BIGINT REFERENCES manuscript_media_objects(id) ON DELETE RESTRICT;

CREATE INDEX manuscript_collections_institution_idx
    ON manuscript_collections (institution_id, name);
CREATE INDEX manuscripts_collection_status_idx
    ON manuscripts (collection_id, record_status, shelfmark);
CREATE INDEX manuscript_pages_manuscript_sequence_idx
    ON manuscript_pages (manuscript_id, sequence_number, id);
CREATE INDEX manuscript_media_objects_license_status_idx
    ON manuscript_media_objects (license_id, object_status);

-- Public catalog metadata is limited to published manuscript records.
CREATE VIEW published_manuscript_catalog AS
SELECT
    m.id, m.collection_id, m.archival_source_id, m.shelfmark, m.title,
    m.language_codes, m.script_description, m.date_display,
    m.date_earliest, m.date_latest, m.physical_description, m.catalog_uri,
    m.created_at, m.updated_at,
    c.name AS collection_name, c.institution_id,
    i.name AS institution_name, i.country_code, i.website_uri
FROM manuscripts AS m
JOIN manuscript_collections AS c ON c.id = m.collection_id
JOIN institutions AS i ON i.id = c.institution_id
WHERE m.record_status = 'published';


-- PostgreSQL expands SELECT p.* when a view is created. Recreate the legacy
-- page view after adding M4 columns so the page catalog can expose folio fields.
CREATE OR REPLACE VIEW displayable_manuscript_pages AS
SELECT p.*
FROM manuscript_pages AS p
JOIN licenses AS l ON l.id = p.license_id
WHERE p.record_status = 'published'
  AND l.review_status = 'verified'
  AND l.allows_display = TRUE;
