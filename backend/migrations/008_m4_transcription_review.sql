-- M4 completion: expert-reviewed transcription revisions and annotation provenance.
-- Text remains private until an expert independently reviews the revision.

ALTER TABLE transcription_revisions
    ADD COLUMN IF NOT EXISTS reviewed_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS reviewed_at TIMESTAMPTZ;

ALTER TABLE transcription_revisions
    ADD CONSTRAINT transcription_revisions_review_metadata_check
    CHECK (
      (review_status = 'reviewed' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
      OR review_status <> 'reviewed'
    );

ALTER TABLE transcription_annotations
    ADD COLUMN IF NOT EXISTS created_by BIGINT REFERENCES users(id) ON DELETE RESTRICT;

CREATE INDEX IF NOT EXISTS transcription_revisions_review_status_idx
    ON transcription_revisions (page_line_id, review_status, revision_number DESC);

CREATE INDEX IF NOT EXISTS transcription_annotations_revision_offsets_idx
    ON transcription_annotations (revision_id, start_offset, end_offset);
