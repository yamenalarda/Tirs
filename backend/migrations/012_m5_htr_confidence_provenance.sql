-- M5 phase 5: preserve raw Kraken recognition-unit confidence and cut provenance.
-- These are raw decoder outputs, not calibrated probabilities or scholarly certainty.
ALTER TABLE transcription_revisions
    ADD COLUMN IF NOT EXISTS htr_raw_confidences JSONB NOT NULL DEFAULT '[]'::jsonb
      CHECK (jsonb_typeof(htr_raw_confidences) = 'array'),
    ADD COLUMN IF NOT EXISTS htr_cuts JSONB NOT NULL DEFAULT '[]'::jsonb
      CHECK (jsonb_typeof(htr_cuts) = 'array'),
    ADD COLUMN IF NOT EXISTS htr_confidence_method TEXT;
