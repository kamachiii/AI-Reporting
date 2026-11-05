-- Dynamic scoped roles and explicit table permissions per registered database.
CREATE TABLE IF NOT EXISTS role_registry (
    role VARCHAR(30) PRIMARY KEY,
    label VARCHAR(80) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_builtin BOOLEAN NOT NULL DEFAULT FALSE,
    requires_source_mapping BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO role_registry (role, label, is_active, is_builtin, requires_source_mapping)
SELECT role, INITCAP(REPLACE(role, '_', ' ')), TRUE, TRUE, FALSE
FROM role_permissions
ON CONFLICT (role) DO NOTHING;

ALTER TABLE users DROP CONSTRAINT IF EXISTS check_role;
ALTER TABLE users ADD CONSTRAINT check_role CHECK (
    role IN ('admin', 'user') OR role ~ '^[a-z][a-z0-9_]{1,29}$'
);

CREATE TABLE IF NOT EXISTS role_source_permissions (
    role VARCHAR(30) NOT NULL REFERENCES role_registry(role) ON DELETE CASCADE,
    db_connection_id INTEGER NOT NULL REFERENCES db_connections(id) ON DELETE CASCADE,
    allowed_tables TEXT[] NOT NULL DEFAULT '{}',
    denied_columns TEXT[] NOT NULL DEFAULT '{}',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (role, db_connection_id)
);

-- Keep old role permissions active until administrators explicitly migrate them.
-- Newly created roles require explicit per-database mappings and remain unusable
-- for data access until at least one source is configured.
