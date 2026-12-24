-- Tirs initial scholarly data model.
-- This migration stores metadata and scholarly work only; it does not ingest images,
-- run HTR, or authorize display/training without a verified license.

CREATE TABLE licenses (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    license_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    rights_holder TEXT,
    license_uri TEXT,
    terms_note TEXT,
    allows_display BOOLEAN NOT NULL DEFAULT FALSE,
    allows_download BOOLEAN NOT NULL DEFAULT FALSE,
    allows_redistribution BOOLEAN NOT NULL DEFAULT FALSE,
    allows_training BOOLEAN NOT NULL DEFAULT FALSE,
    attribution_required BOOLEAN NOT NULL DEFAULT TRUE,
    review_status TEXT NOT NULL DEFAULT 'pending'
        CHECK (review_status IN ('pending', 'verified', 'rejected')),
    reviewed_by TEXT,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (
        (review_status = 'verified' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
        OR review_status <> 'verified'
    )
);

CREATE TABLE archival_sources (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    institution TEXT NOT NULL,
    collection_name TEXT,
    shelfmark TEXT,
    title TEXT NOT NULL,
    catalog_uri TEXT,
    bibliographic_citation TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE manuscript_pages (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES archival_sources(id) ON DELETE RESTRICT,
    page_label TEXT NOT NULL,
    image_object_key TEXT NOT NULL,
    image_sha256 CHAR(64) NOT NULL CHECK (image_sha256 ~ '^[0-9a-f]{64}$'),
    media_type TEXT NOT NULL,
    width_px INTEGER CHECK (width_px IS NULL OR width_px > 0),
    height_px INTEGER CHECK (height_px IS NULL OR height_px > 0),
    license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    record_status TEXT NOT NULL DEFAULT 'draft'
        CHECK (record_status IN ('draft', 'published', 'withdrawn')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_id, page_label)
);

CREATE TABLE page_lines (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    page_id BIGINT NOT NULL REFERENCES manuscript_pages(id) ON DELETE RESTRICT,
    line_number INTEGER NOT NULL CHECK (line_number > 0),
    baseline JSONB NOT NULL CHECK (
        jsonb_typeof(baseline) = 'array' AND jsonb_array_length(baseline) >= 2
    ),
    polygon JSONB NOT NULL CHECK (
        jsonb_typeof(polygon) = 'array' AND jsonb_array_length(polygon) >= 3
    ),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (page_id, line_number)
);

CREATE TABLE transcription_revisions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    page_line_id BIGINT NOT NULL REFERENCES page_lines(id) ON DELETE RESTRICT,
    revision_number INTEGER NOT NULL CHECK (revision_number > 0),
    text_syriac TEXT NOT NULL,
    transliteration_ar TEXT,
    transliteration_latn TEXT,
    origin TEXT NOT NULL CHECK (origin IN ('human', 'htr', 'import')),
    review_status TEXT NOT NULL DEFAULT 'draft'
        CHECK (review_status IN ('draft', 'unreviewed', 'reviewed', 'rejected')),
    created_by TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (page_line_id, revision_number)
);

CREATE TABLE transcription_annotations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    revision_id BIGINT NOT NULL REFERENCES transcription_revisions(id) ON DELETE RESTRICT,
    start_offset INTEGER NOT NULL CHECK (start_offset >= 0),
    end_offset INTEGER NOT NULL CHECK (end_offset > start_offset),
    segment_text TEXT NOT NULL,
    reading_status TEXT NOT NULL
        CHECK (reading_status IN ('clear', 'uncertain', 'restored')),
    note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE dictionary_sources (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title TEXT NOT NULL,
    bibliographic_citation TEXT NOT NULL,
    source_uri TEXT,
    license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE dictionary_entries (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id BIGINT NOT NULL REFERENCES dictionary_sources(id) ON DELETE RESTRICT,
    license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    lemma TEXT NOT NULL,
    normalized_lemma TEXT NOT NULL,
    language_code TEXT NOT NULL,
    gloss TEXT NOT NULL,
    grammatical_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX dictionary_entries_normalized_lemma_idx
    ON dictionary_entries (normalized_lemma);

CREATE TABLE word_dictionary_candidates (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    revision_id BIGINT NOT NULL REFERENCES transcription_revisions(id) ON DELETE RESTRICT,
    token_index INTEGER NOT NULL CHECK (token_index >= 0),
    surface_form TEXT NOT NULL,
    dictionary_entry_id BIGINT NOT NULL REFERENCES dictionary_entries(id) ON DELETE RESTRICT,
    candidate_rank INTEGER NOT NULL CHECK (candidate_rank > 0),
    selected BOOLEAN NOT NULL DEFAULT FALSE,
    selected_by TEXT,
    selected_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (revision_id, token_index, dictionary_entry_id),
    CHECK (
        (selected = TRUE AND selected_by IS NOT NULL AND selected_at IS NOT NULL)
        OR selected = FALSE
    )
);

CREATE UNIQUE INDEX one_selected_dictionary_candidate_per_token
    ON word_dictionary_candidates (revision_id, token_index)
    WHERE selected = TRUE;

CREATE TABLE translation_suggestions (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    revision_id BIGINT NOT NULL REFERENCES transcription_revisions(id) ON DELETE RESTRICT,
    target_language TEXT NOT NULL,
    suggestion_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'unreviewed_suggestion'
        CHECK (status IN ('unreviewed_suggestion', 'accepted', 'rejected')),
    model_identifier TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE translation_suggestion_sources (
    suggestion_id BIGINT NOT NULL REFERENCES translation_suggestions(id) ON DELETE RESTRICT,
    dictionary_entry_id BIGINT NOT NULL REFERENCES dictionary_entries(id) ON DELETE RESTRICT,
    retrieval_rank INTEGER NOT NULL CHECK (retrieval_rank > 0),
    PRIMARY KEY (suggestion_id, dictionary_entry_id)
);

CREATE TABLE expert_training_approvals (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    revision_id BIGINT NOT NULL UNIQUE
        REFERENCES transcription_revisions(id) ON DELETE RESTRICT,
    expert_identifier TEXT NOT NULL,
    approval_note TEXT,
    approved_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Only pages with a verified display permission are exposed through this view.
CREATE VIEW displayable_manuscript_pages AS
SELECT p.*
FROM manuscript_pages AS p
JOIN licenses AS l ON l.id = p.license_id
WHERE p.record_status = 'published'
  AND l.review_status = 'verified'
  AND l.allows_display = TRUE;

-- Training eligibility requires both an expert-approved transcription revision
-- and an independently verified page license that explicitly permits training.
CREATE VIEW training_eligible_revisions AS
SELECT
    tr.id AS revision_id,
    tr.page_line_id,
    pp.id AS page_id,
    pp.image_object_key,
    pp.image_sha256,
    pp.license_id,
    eta.expert_identifier,
    eta.approved_at
FROM transcription_revisions AS tr
JOIN expert_training_approvals AS eta ON eta.revision_id = tr.id
JOIN page_lines AS pl ON pl.id = tr.page_line_id
JOIN manuscript_pages AS pp ON pp.id = pl.page_id
JOIN licenses AS l ON l.id = pp.license_id
WHERE tr.review_status = 'reviewed'
  AND l.review_status = 'verified'
  AND l.allows_training = TRUE;
