-- M4 extension: provenance-aware research notes and expert-reviewed line geometry.

ALTER TABLE page_lines
    ADD COLUMN IF NOT EXISTS submitted_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS review_status TEXT NOT NULL DEFAULT 'legacy'
      CHECK (review_status IN ('legacy', 'draft', 'reviewed', 'rejected')),
    ADD COLUMN IF NOT EXISTS reviewed_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS page_lines_review_status_idx
    ON page_lines (page_id, review_status, line_number);

CREATE TABLE manuscript_research_notes (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    manuscript_id BIGINT NOT NULL REFERENCES manuscripts(id) ON DELETE RESTRICT,
    page_id BIGINT REFERENCES manuscript_pages(id) ON DELETE RESTRICT,
    user_id BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    note_type TEXT NOT NULL DEFAULT 'research'
      CHECK (note_type IN ('research', 'codicology', 'palaeography', 'rights', 'question')),
    body TEXT NOT NULL CHECK (length(btrim(body)) BETWEEN 1 AND 12000),
    visibility TEXT NOT NULL DEFAULT 'private'
      CHECK (visibility IN ('private')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (page_id IS NULL OR page_id > 0)
);

CREATE INDEX manuscript_research_notes_owner_idx
    ON manuscript_research_notes (manuscript_id, user_id, created_at DESC);
CREATE INDEX manuscript_research_notes_page_idx
    ON manuscript_research_notes (page_id, created_at DESC)
    WHERE page_id IS NOT NULL;

-- Existing line geometry is retained as legacy data. New geometry enters as
-- draft and is not exposed by the public line API until an expert reviews it.
