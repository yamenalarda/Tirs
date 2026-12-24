-- Query indexes for the read-only scholarly API.
-- Safe to apply to existing installations after 001_initial_scholarly_schema.sql.

CREATE INDEX IF NOT EXISTS transcription_revisions_reviewed_line_idx
    ON transcription_revisions (page_line_id, revision_number DESC)
    WHERE review_status = 'reviewed';

CREATE INDEX IF NOT EXISTS transcription_annotations_revision_offset_idx
    ON transcription_annotations (revision_id, start_offset, id);

CREATE INDEX IF NOT EXISTS word_dictionary_candidates_revision_token_idx
    ON word_dictionary_candidates (revision_id, token_index, candidate_rank);
