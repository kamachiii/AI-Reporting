CREATE TABLE IF NOT EXISTS admin_error_incidents (
    id BIGSERIAL PRIMARY KEY,
    fingerprint CHAR(64) NOT NULL UNIQUE,
    category VARCHAR(64) NOT NULL,
    code VARCHAR(64) NOT NULL,
    cause_type VARCHAR(64) NOT NULL,
    reason_code VARCHAR(64) NOT NULL,
    branch_code VARCHAR(50),
    role VARCHAR(64),
    summary VARCHAR(255) NOT NULL,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    occurrence_count INTEGER NOT NULL DEFAULT 1 CHECK (occurrence_count > 0),
    status VARCHAR(20) NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'acknowledged', 'resolved')),
    acknowledged_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    acknowledged_at TIMESTAMPTZ,
    resolved_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    resolved_at TIMESTAMPTZ,
    last_audit_id INTEGER REFERENCES audit_logs(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_admin_error_incidents_status_seen
    ON admin_error_incidents (status, last_seen_at DESC);

CREATE INDEX IF NOT EXISTS idx_admin_error_incidents_last_audit
    ON admin_error_incidents (last_audit_id);
