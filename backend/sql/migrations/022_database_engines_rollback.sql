-- Only after application rollback and removal of non-PostgreSQL source references.
ALTER TABLE db_connections DROP COLUMN IF EXISTS source_revision;
ALTER TABLE db_connections DROP COLUMN IF EXISTS connection_options;
ALTER TABLE db_connections DROP COLUMN IF EXISTS db_schemas;
ALTER TABLE db_connections DROP COLUMN IF EXISTS db_engine;
