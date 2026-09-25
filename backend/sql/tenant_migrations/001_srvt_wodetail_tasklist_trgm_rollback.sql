-- Tenant rollback: remove the tasklist search index; keep pg_trgm for other consumers
DROP INDEX CONCURRENTLY IF EXISTS public.idx_srvt_wodetail_nama_tasklist_trgm;
