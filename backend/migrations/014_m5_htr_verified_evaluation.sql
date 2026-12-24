-- M5 phase 7: server-executed held-out evaluation jobs.
CREATE TABLE htr_model_evaluation_jobs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    model_id BIGINT NOT NULL REFERENCES htr_models(id) ON DELETE RESTRICT,
    evaluation_export_id BIGINT NOT NULL REFERENCES htr_dataset_exports(id) ON DELETE RESTRICT,
    requested_by BIGINT NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    status TEXT NOT NULL DEFAULT 'queued'
      CHECK (status IN ('queued', 'running', 'completed', 'failed', 'revoked')),
    evaluation_id BIGINT REFERENCES htr_model_evaluations(id) ON DELETE RESTRICT,
    report_object_key TEXT,
    report_sha256 CHAR(64) CHECK (report_sha256 IS NULL OR report_sha256 ~ '^[0-9a-f]{64}$'),
    error_code TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    started_at TIMESTAMPTZ,
    completed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (model_id, evaluation_export_id)
);
CREATE INDEX htr_model_evaluation_jobs_queue_idx
    ON htr_model_evaluation_jobs (status, created_at, id);

CREATE OR REPLACE FUNCTION revoke_htr_evaluation_jobs_for_export()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.status = 'revoked' AND OLD.status <> 'revoked' THEN
        UPDATE htr_model_evaluation_jobs
        SET status = 'revoked', updated_at = NOW(), completed_at = NOW()
        WHERE evaluation_export_id = NEW.id AND status IN ('queued', 'running');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER htr_export_revokes_evaluation_jobs
AFTER UPDATE OF status ON htr_dataset_exports
FOR EACH ROW EXECUTE FUNCTION revoke_htr_evaluation_jobs_for_export();

CREATE OR REPLACE FUNCTION revoke_htr_evaluation_jobs_for_model()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.status IN ('revoked', 'retired') AND OLD.status NOT IN ('revoked', 'retired') THEN
        UPDATE htr_model_evaluation_jobs
        SET status = 'revoked', updated_at = NOW(), completed_at = NOW()
        WHERE model_id = NEW.id AND status IN ('queued', 'running');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER htr_model_revokes_evaluation_jobs
AFTER UPDATE OF status ON htr_models
FOR EACH ROW EXECUTE FUNCTION revoke_htr_evaluation_jobs_for_model();
