-- M5 phase 3: separate processing rights and private inference jobs.
-- Processing permission is distinct from display, download, redistribution,
-- and training permission. Existing licenses remain denied by default.
ALTER TABLE licenses
    ADD COLUMN IF NOT EXISTS allows_processing BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE htr_models
    ADD COLUMN IF NOT EXISTS artifact_object_key TEXT
      CHECK (artifact_object_key IS NULL OR
        (artifact_object_key !~ '(^/|(^|/)\.\.(/|$))'));

CREATE TABLE htr_inference_jobs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    page_id BIGINT NOT NULL REFERENCES manuscript_pages(id) ON DELETE RESTRICT,
    model_id BIGINT NOT NULL REFERENCES htr_models(id) ON DELETE RESTRICT,
    requested_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'queued'
      CHECK (status IN ('queued', 'running', 'completed', 'failed', 'revoked')),
    result_revision_ids JSONB NOT NULL DEFAULT '[]'::jsonb
      CHECK (jsonb_typeof(result_revision_ids) = 'array'),
    error_code TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX htr_inference_jobs_queue_idx
    ON htr_inference_jobs (status, created_at, id);

CREATE INDEX htr_inference_jobs_page_idx
    ON htr_inference_jobs (page_id, created_at DESC);

-- Rights changes revoke queued/running jobs before they can publish predictions.
CREATE OR REPLACE FUNCTION revoke_htr_jobs_for_processing_rights()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.allows_processing = TRUE AND
       (NEW.allows_processing = FALSE OR NEW.review_status <> 'verified') THEN
        UPDATE htr_inference_jobs j
        SET status = 'revoked', updated_at = NOW(), completed_at = NOW()
        FROM manuscript_pages p
        WHERE j.page_id = p.id AND p.license_id = NEW.id
          AND j.status IN ('queued', 'running');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER license_processing_rights_revoke_htr_jobs
AFTER UPDATE OF allows_processing, review_status ON licenses
FOR EACH ROW EXECUTE FUNCTION revoke_htr_jobs_for_processing_rights();

CREATE OR REPLACE FUNCTION revoke_htr_jobs_for_model()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.status <> 'validated' AND OLD.status = 'validated' THEN
        UPDATE htr_inference_jobs
        SET status = 'revoked', updated_at = NOW(), completed_at = NOW()
        WHERE model_id = NEW.id AND status IN ('queued', 'running');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER htr_model_status_revoke_jobs
AFTER UPDATE OF status ON htr_models
FOR EACH ROW EXECUTE FUNCTION revoke_htr_jobs_for_model();
