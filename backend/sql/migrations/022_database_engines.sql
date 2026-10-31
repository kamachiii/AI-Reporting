-- Tenant source engine metadata. Existing connections retain asyncpg TLS defaults.
ALTER TABLE db_connections ADD COLUMN IF NOT EXISTS db_engine VARCHAR(20) NOT NULL DEFAULT 'postgresql';
ALTER TABLE db_connections ADD COLUMN IF NOT EXISTS db_schemas JSONB NOT NULL DEFAULT '["public"]'::jsonb;
ALTER TABLE db_connections ADD COLUMN IF NOT EXISTS connection_options JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE db_connections ADD COLUMN IF NOT EXISTS source_revision INTEGER NOT NULL DEFAULT 1;
