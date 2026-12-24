-- M10: immutable expert-approval events and exact reviewed-source binding.
ALTER TABLE expert_training_approvals
    ADD COLUMN IF NOT EXISTS approval_snapshot_sha256 CHAR(64)
      CHECK (approval_snapshot_sha256 IS NULL OR approval_snapshot_sha256 ~ '^[0-9a-f]{64}$');

CREATE TABLE htr_training_approval_events (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    approval_id BIGINT NOT NULL REFERENCES expert_training_approvals(id) ON DELETE RESTRICT,
    revision_id BIGINT NOT NULL REFERENCES transcription_revisions(id) ON DELETE RESTRICT,
    event_type TEXT NOT NULL CHECK (event_type IN ('approved', 'reapproved', 'revoked')),
    approval_status TEXT NOT NULL CHECK (approval_status IN ('active', 'revoked')),
    approval_snapshot_sha256 CHAR(64)
      CHECK (approval_snapshot_sha256 IS NULL OR approval_snapshot_sha256 ~ '^[0-9a-f]{64}$'),
    approved_by_user_id BIGINT REFERENCES users(id) ON DELETE RESTRICT,
    expert_identifier TEXT NOT NULL,
    approval_note TEXT,
    approved_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX htr_training_approval_events_latest_idx
    ON htr_training_approval_events (approval_id, id DESC);

CREATE OR REPLACE FUNCTION append_htr_training_approval_event()
RETURNS TRIGGER AS $$
DECLARE
    event_kind TEXT;
BEGIN
    IF TG_OP = 'INSERT' THEN
        event_kind := 'approved';
    ELSIF NEW.approval_status = 'revoked' AND OLD.approval_status <> 'revoked' THEN
        event_kind := 'revoked';
    ELSE
        event_kind := 'reapproved';
    END IF;
    INSERT INTO htr_training_approval_events (
        approval_id, revision_id, event_type, approval_status,
        approval_snapshot_sha256, approved_by_user_id, expert_identifier,
        approval_note, approved_at, revoked_at
    ) VALUES (
        NEW.id, NEW.revision_id, event_kind, NEW.approval_status,
        NEW.approval_snapshot_sha256, NEW.approved_by_user_id, NEW.expert_identifier,
        NEW.approval_note, NEW.approved_at, NEW.revoked_at
    );
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER expert_training_approval_event_append
AFTER INSERT OR UPDATE ON expert_training_approvals
FOR EACH ROW EXECUTE FUNCTION append_htr_training_approval_event();

CREATE OR REPLACE FUNCTION prevent_htr_approval_event_mutation()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'HTR approval events are append-only';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER htr_approval_events_immutable
BEFORE UPDATE OR DELETE ON htr_training_approval_events
FOR EACH ROW EXECUTE FUNCTION prevent_htr_approval_event_mutation();

ALTER TABLE htr_dataset_export_items
    ADD COLUMN IF NOT EXISTS training_approval_event_id BIGINT
      REFERENCES htr_training_approval_events(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS approval_snapshot_sha256 CHAR(64)
      CHECK (approval_snapshot_sha256 IS NULL OR approval_snapshot_sha256 ~ '^[0-9a-f]{64}$');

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
    eta.id AS approval_id,
    current_event.id AS approval_event_id,
    eta.approval_snapshot_sha256,
    tr.transcription_license_id,
    eta.expert_identifier,
    eta.approved_by_user_id,
    eta.approved_at
FROM transcription_revisions AS tr
JOIN expert_training_approvals AS eta ON eta.revision_id = tr.id
JOIN LATERAL (
    SELECT event.id, event.approval_status, event.approval_snapshot_sha256
    FROM htr_training_approval_events event
    WHERE event.approval_id = eta.id
    ORDER BY event.id DESC
    LIMIT 1
) AS current_event ON TRUE
JOIN page_lines AS pl ON pl.id = tr.page_line_id
JOIN manuscript_pages AS pp ON pp.id = pl.page_id
JOIN licenses AS l ON l.id = pp.license_id
JOIN licenses AS tl ON tl.id = tr.transcription_license_id
WHERE tr.review_status = 'reviewed'
  AND pl.review_status = 'reviewed'
  AND pp.record_status = 'published'
  AND l.review_status = 'verified'
  AND l.allows_training = TRUE
  AND tl.review_status = 'verified'
  AND tl.allows_training = TRUE
  AND eta.approval_status = 'active'
  AND eta.approved_by_user_id IS NOT NULL
  AND eta.revoked_at IS NULL
  AND eta.approval_snapshot_sha256 IS NOT NULL
  AND current_event.approval_status = 'active'
  AND current_event.approval_snapshot_sha256 = eta.approval_snapshot_sha256;


-- A transcription-text license is an independent training gate just like the
-- page-image license. Revoke every dependent snapshot when either one changes.
CREATE OR REPLACE FUNCTION revoke_htr_exports_for_license()
RETURNS TRIGGER AS $$
BEGIN
    IF OLD.allows_training = TRUE AND
       (NEW.allows_training = FALSE OR NEW.review_status <> 'verified') THEN
        UPDATE htr_dataset_exports e
        SET status = 'revoked'
        FROM htr_dataset_export_items i
        WHERE i.export_id = e.id
          AND (i.license_id = NEW.id OR i.transcription_license_id = NEW.id)
          AND e.status IN ('prepared', 'exported');
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;
