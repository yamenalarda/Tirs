-- M16: bounded per-email throttling for account creation and password login.
-- Store only a scoped SHA-256 subject key; never persist raw email addresses here.
CREATE TABLE auth_rate_limits (
    scope TEXT NOT NULL CHECK (scope IN ('login', 'register')),
    subject_hash CHAR(64) NOT NULL CHECK (subject_hash ~ '^[0-9a-f]{64}$'),
    window_started_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    blocked_until TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (scope, subject_hash)
);

CREATE INDEX auth_rate_limits_updated_at_idx
    ON auth_rate_limits (updated_at);
