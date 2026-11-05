-- Manual rollback for 030. Dropping the mode columns restores the previous
-- allowlist-only interpretation. Review configured deny lists before running.

ALTER TABLE role_source_permissions
    DROP COLUMN IF EXISTS permission_mode,
    DROP COLUMN IF EXISTS denied_tables;

ALTER TABLE role_permissions
    DROP COLUMN IF EXISTS permission_mode,
    DROP COLUMN IF EXISTS denied_tables;
