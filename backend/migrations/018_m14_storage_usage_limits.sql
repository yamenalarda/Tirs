-- M14: conservative private-object storage and egress guard.
CREATE TABLE IF NOT EXISTS storage_quota_monthly (
    month_start DATE PRIMARY KEY,
    min_stored_bytes BIGINT NOT NULL CHECK (min_stored_bytes >= 0),
    first_nonzero_at TIMESTAMPTZ,
    egress_bytes BIGINT NOT NULL DEFAULT 0 CHECK (egress_bytes >= 0),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
