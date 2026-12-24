-- M8: grounded translation evidence and independent review provenance.
ALTER TABLE translation_suggestions
    ADD COLUMN source_text_sha256 CHAR(64),
    ADD COLUMN created_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN reviewed_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN reviewed_at TIMESTAMPTZ,
    ADD COLUMN review_note TEXT;

ALTER TABLE translation_suggestions
    ADD CONSTRAINT translation_suggestions_source_hash_check
    CHECK (source_text_sha256 IS NULL OR source_text_sha256 ~ '^[0-9a-f]{64}$');

ALTER TABLE translation_suggestions
    ADD CONSTRAINT translation_suggestions_review_pair_check
    CHECK (
      (reviewed_by IS NULL AND reviewed_at IS NULL)
      OR (reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)
    );

CREATE TABLE translation_suggestion_evidence (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    suggestion_id BIGINT NOT NULL
        REFERENCES translation_suggestions(id) ON DELETE RESTRICT,
    dictionary_entry_id BIGINT
        REFERENCES dictionary_entries(id) ON DELETE RESTRICT,
    dictionary_sense_id BIGINT
        REFERENCES dictionary_entry_senses(id) ON DELETE RESTRICT,
    annotation_id BIGINT
        REFERENCES transcription_annotations(id) ON DELETE RESTRICT,
    bibliography_id BIGINT
        REFERENCES research_bibliography(id) ON DELETE RESTRICT,
    evidence_role TEXT NOT NULL DEFAULT 'lexical'
        CHECK (evidence_role IN ('lexical', 'grammatical', 'textual', 'bibliographic', 'contextual')),
    retrieval_rank INTEGER CHECK (retrieval_rank IS NULL OR retrieval_rank > 0),
    locator TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (num_nonnulls(dictionary_entry_id, dictionary_sense_id, annotation_id, bibliography_id) = 1)
);

CREATE INDEX translation_suggestion_evidence_suggestion_idx
    ON translation_suggestion_evidence (suggestion_id, evidence_role, retrieval_rank);

CREATE INDEX translation_suggestions_revision_status_idx
    ON translation_suggestions (revision_id, status, generated_at DESC);
