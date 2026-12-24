-- M5 foundation: explicit training consent, immutable dataset snapshots, and HTR model provenance.
-- Legacy approvals are intentionally not eligible until a real user re-confirms them.

ALTER TABLE expert_training_approvals
    ADD COLUMN IF NOT EXISTS approved_by_user_id BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS approval_status TEXT NOT NULL DEFAULT 'active'
      CHECK (approval_status IN ('active', 'revoked')),
    ADD COLUMN IF NOT EXISTS revoked_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS expert_training_approvals_status_idx
    ON expert_training_approvals (approval_status, revision_id);

-- Rebuild the eligibility view: display rights alone are insufficient; explicit
-- training permission, a current expert approval, and reviewed line geometry
-- are all required. Legacy rows without a linked authenticated reviewer are held.
DROP VIEW IF EXISTS training_eligible_revisions;
CREATE VIEW training_eligible_revisions AS
SELECT
    tr.id AS revision_id,
    tr.page_line_id,
    pp.id AS page_id,
    pp.manuscript_id,
    pp.image_object_key,
    pp.image_sha256,
    pp.license_id,
    eta.expert_identifier,
    eta.approved_by_user_id,
    eta.approved_at
FROM transcription_revisions AS tr
JOIN expert_training_approvals AS eta ON eta.revision_id = tr.id
JOIN page_lines AS pl ON pl.id = tr.page_line_id
JOIN manuscript_pages AS pp ON pp.id = pl.page_id
JOIN licenses AS l ON l.id = pp.license_id
WHERE tr.review_status = 'reviewed'
  AND pl.review_status IN ('legacy', 'reviewed')
  AND pp.record_status = 'published'
  AND l.review_status = 'verified'
  AND l.allows_training = TRUE
  AND eta.approval_status = 'active'
  AND eta.approved_by_user_id IS NOT NULL
  AND eta.revoked_at IS NULL;

CREATE TABLE htr_dataset_exports (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_name TEXT NOT NULL,
    dataset_version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'prepared'
      CHECK (status IN ('prepared', 'exported', 'revoked', 'failed')),
    created_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    item_count INTEGER NOT NULL DEFAULT 0 CHECK (item_count >= 0),
    manifest_sha256 CHAR(64)
      CHECK (manifest_sha256 IS NULL OR manifest_sha256 ~ '^[0-9a-f]{64}$'),
    export_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    exported_at TIMESTAMPTZ,
    UNIQUE (dataset_name, dataset_version)
);

CREATE TABLE htr_dataset_export_items (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    export_id BIGINT NOT NULL REFERENCES htr_dataset_exports(id) ON DELETE RESTRICT,
    revision_id BIGINT NOT NULL REFERENCES transcription_revisions(id) ON DELETE RESTRICT,
    page_id BIGINT NOT NULL REFERENCES manuscript_pages(id) ON DELETE RESTRICT,
    license_id BIGINT NOT NULL REFERENCES licenses(id) ON DELETE RESTRICT,
    image_sha256 CHAR(64) NOT NULL CHECK (image_sha256 ~ '^[0-9a-f]{64}$'),
    split TEXT NOT NULL CHECK (split IN ('train', 'validation', 'test')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (export_id, revision_id)
);

CREATE INDEX htr_dataset_export_items_split_idx
    ON htr_dataset_export_items (export_id, split, page_id);

CREATE TABLE htr_models (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    engine_name TEXT NOT NULL DEFAULT 'kraken',
    engine_version TEXT NOT NULL,
    artifact_sha256 CHAR(64) NOT NULL CHECK (artifact_sha256 ~ '^[0-9a-f]{64}$'),
    artifact_license TEXT NOT NULL,
    training_export_id BIGINT REFERENCES htr_dataset_exports(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'candidate'
      CHECK (status IN ('candidate', 'validated', 'retired', 'revoked')),
    created_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_name, model_version)
);

CREATE TABLE htr_model_evaluations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_id BIGINT NOT NULL REFERENCES htr_models(id) ON DELETE RESTRICT,
    evaluation_export_id BIGINT NOT NULL REFERENCES htr_dataset_exports(id) ON DELETE RESTRICT,
    cer NUMERIC(8,6) CHECK (cer IS NULL OR cer >= 0),
    wer NUMERIC(8,6) CHECK (wer IS NULL OR wer >= 0),
    character_count BIGINT NOT NULL DEFAULT 0 CHECK (character_count >= 0),
    word_count BIGINT NOT NULL DEFAULT 0 CHECK (word_count >= 0),
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    evaluated_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_id, evaluation_export_id)
);

ALTER TABLE transcription_revisions
    ADD COLUMN IF NOT EXISTS htr_model_id BIGINT REFERENCES htr_models(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS htr_confidence NUMERIC(6,5)
      CHECK (htr_confidence IS NULL OR htr_confidence BETWEEN 0 AND 1);

CREATE INDEX IF NOT EXISTS transcription_revisions_htr_model_idx
    ON transcription_revisions (htr_model_id, created_at DESC)
    WHERE htr_model_id IS NOT NULL;
