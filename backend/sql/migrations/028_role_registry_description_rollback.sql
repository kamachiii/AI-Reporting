-- Manual rollback only. This permanently deletes role descriptions.
ALTER TABLE role_registry
    DROP COLUMN IF EXISTS description;
