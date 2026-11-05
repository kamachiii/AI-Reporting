-- Expose the permission mode administrators can choose per role and per source.
-- unrestricted: every table in the source is readable unless a column rule applies.
-- allow: only the listed tables are readable.
-- deny: every table is readable except the listed tables.
-- Existing rows with an allowlist keep mode 'allow' and are unchanged.
-- Rows without any allowlist previously had no data access at all, so they
-- become 'unrestricted' to match the agreed default: unconfigured means all.

ALTER TABLE role_permissions
    ADD COLUMN IF NOT EXISTS permission_mode VARCHAR(20) NOT NULL DEFAULT 'allow'
        CHECK (permission_mode IN ('unrestricted', 'allow', 'deny')),
    ADD COLUMN IF NOT EXISTS denied_tables TEXT[] NOT NULL DEFAULT '{}';

ALTER TABLE role_source_permissions
    ADD COLUMN IF NOT EXISTS permission_mode VARCHAR(20) NOT NULL DEFAULT 'allow'
        CHECK (permission_mode IN ('unrestricted', 'allow', 'deny')),
    ADD COLUMN IF NOT EXISTS denied_tables TEXT[] NOT NULL DEFAULT '{}';

UPDATE role_permissions
SET permission_mode = 'unrestricted'
WHERE permission_mode = 'allow' AND cardinality(allowed_tables) = 0;

UPDATE role_source_permissions
SET permission_mode = 'unrestricted'
WHERE permission_mode = 'allow' AND cardinality(allowed_tables) = 0;
