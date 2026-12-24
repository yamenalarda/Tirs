-- M5 phase 2: authenticated validation provenance for registered HTR models.
ALTER TABLE htr_models
    ADD COLUMN IF NOT EXISTS validated_by BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS validated_at TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS validation_note TEXT;

ALTER TABLE htr_models
    ADD CONSTRAINT htr_models_validation_provenance_check
    CHECK (
      (status = 'validated' AND validated_by IS NOT NULL
       AND validated_at IS NOT NULL AND validation_note IS NOT NULL
       AND length(trim(validation_note)) >= 20)
      OR status <> 'validated'
    );

CREATE INDEX IF NOT EXISTS htr_models_status_created_idx
    ON htr_models (status, created_at DESC);
