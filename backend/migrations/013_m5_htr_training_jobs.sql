-- M5 phase 6: auditable, isolated Kraken recognition training jobs.
CREATE TABLE htr_training_jobs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    dataset_export_id BIGINT NOT NULL REFERENCES htr_dataset_exports(id) ON DELETE RESTRICT,
    requested_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    model_name TEXT NOT NULL,
    model_version TEXT NOT NULL,
    artifact_license TEXT NOT NULL,
    architecture TEXT NOT NULL CHECK (architecture IN ('vgsl', 'ppocrv6')),
    epochs INTEGER NOT NULL CHECK (epochs BETWEEN 1 AND 200),
    batch_size INTEGER NOT NULL CHECK (batch_size BETWEEN 1 AND 64),
    seed INTEGER NOT NULL DEFAULT 42,
    status TEXT NOT NULL DEFAULT 'queued'
      CHECK (status IN ('queued', 'running', 'completed', 'failed', 'revoked')),
    model_id BIGINT REFERENCES htr_models(id) ON DELETE RESTRICT,
    output_metadata JSONB NOT NULL DEFAULT '{}'::jsonb
      CHECK (jsonb_typeof(output_metadata) = 'object'),
    error_code TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_name, model_version)
);

CREATE INDEX htr_training_jobs_queue_idx
    ON htr_training_jobs (status, created_at, id);

CREATE INDEX htr_training_jobs_dataset_idx
    ON htr_training_jobs (dataset_export_id, created_at DESC);

CREATE OR REPLACE FUNCTION revoke_htr_training_jobs_for_export()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.status = 'revoked' AND OLD.status <> 'revoked' THEN
        UPDATE htr_training_jobs
        SET status = 'revoked', updated_at = NOW(), completed_at = NOW()
        WHERE dataset_export_id = NEW.id AND status IN ('queued', 'running');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER htr_export_revokes_training_jobs
AFTER UPDATE OF status ON htr_dataset_exports
FOR EACH ROW EXECUTE FUNCTION revoke_htr_training_jobs_for_export();
