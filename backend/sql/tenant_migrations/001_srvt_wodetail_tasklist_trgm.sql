-- Tenant migration: accelerate substring filters used for periodic service tasklists
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_srvt_wodetail_nama_tasklist_trgm
    ON public.srvt_wodetail USING gin (nama_tasklist gin_trgm_ops);
