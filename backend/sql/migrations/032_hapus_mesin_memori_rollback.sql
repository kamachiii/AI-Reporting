-- Rollback 032: pulihkan tabel mesin memori lama persis seperti DDL sebelumnya.
-- Jalankan hanya bila fitur jalur lama (chat_mode 'tier1') benar-benar akan dipakai.
-- Urutan penting: promosi_kb.memory_id mereferensikan sql_memory.

CREATE TABLE IF NOT EXISTS public.sql_memory (
    id integer NOT NULL,
    tenant_id integer NOT NULL,
    pertanyaan_ternormalisasi text NOT NULL,
    sql text NOT NULL,
    plan_json jsonb,
    status character varying(20) DEFAULT 'pending'::character varying NOT NULL,
    sumber character varying(30) DEFAULT 'tier1'::character varying NOT NULL,
    times_used integer DEFAULT 0 NOT NULL,
    last_used timestamp with time zone,
    fingerprint_tabel text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    ringkasan text,
    saran jsonb,
    CONSTRAINT check_sql_memory_status CHECK (((status)::text = ANY ((ARRAY['approved'::character varying, 'pending'::character varying, 'rejected'::character varying, 'stale'::character varying])::text[])))
);

CREATE SEQUENCE IF NOT EXISTS public.sql_memory_id_seq
    AS integer START WITH 1 INCREMENT BY 1 NO MINVALUE NO MAXVALUE CACHE 1;

ALTER SEQUENCE public.sql_memory_id_seq OWNED BY public.sql_memory.id;
ALTER TABLE ONLY public.sql_memory ALTER COLUMN id SET DEFAULT nextval('public.sql_memory_id_seq'::regclass);
ALTER TABLE ONLY public.sql_memory ADD CONSTRAINT sql_memory_pkey PRIMARY KEY (id);
CREATE INDEX IF NOT EXISTS idx_sql_memory_lookup ON public.sql_memory USING btree (tenant_id, pertanyaan_ternormalisasi);
CREATE INDEX IF NOT EXISTS idx_sql_memory_approved ON public.sql_memory USING btree (tenant_id, pertanyaan_ternormalisasi) WHERE ((status)::text = 'approved'::text);
ALTER TABLE ONLY public.sql_memory
    ADD CONSTRAINT fk_sql_memory_tenants FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE;

CREATE TABLE IF NOT EXISTS public.promosi_kb (
    id integer NOT NULL,
    tenant_id integer NOT NULL,
    memory_id integer,
    pertanyaan text NOT NULL,
    sql text NOT NULL,
    ringkasan text,
    status character varying(20) DEFAULT 'diusulkan'::character varying NOT NULL,
    dibuat_oleh integer,
    diputus_oleh integer,
    alasan text,
    created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT promosi_kb_status_check CHECK (((status)::text = ANY ((ARRAY['diusulkan'::character varying, 'disetujui'::character varying, 'ditolak'::character varying, 'kedaluwarsa'::character varying])::text[])))
);

CREATE SEQUENCE IF NOT EXISTS public.promosi_kb_id_seq
    AS integer START WITH 1 INCREMENT BY 1 NO MINVALUE NO MAXVALUE CACHE 1;

ALTER SEQUENCE public.promosi_kb_id_seq OWNED BY public.promosi_kb.id;
ALTER TABLE ONLY public.promosi_kb ALTER COLUMN id SET DEFAULT nextval('public.promosi_kb_id_seq'::regclass);
ALTER TABLE ONLY public.promosi_kb ADD CONSTRAINT promosi_kb_pkey PRIMARY KEY (id);
ALTER TABLE ONLY public.promosi_kb ADD CONSTRAINT promosi_kb_tenant_id_pertanyaan_key UNIQUE (tenant_id, pertanyaan);
CREATE INDEX IF NOT EXISTS idx_promosi_kb_tenant_status ON public.promosi_kb USING btree (tenant_id, status);
ALTER TABLE ONLY public.promosi_kb
    ADD CONSTRAINT promosi_kb_memory_id_fkey FOREIGN KEY (memory_id) REFERENCES public.sql_memory(id) ON DELETE SET NULL;
ALTER TABLE ONLY public.promosi_kb
    ADD CONSTRAINT promosi_kb_dibuat_oleh_fkey FOREIGN KEY (dibuat_oleh) REFERENCES public.users(id) ON DELETE SET NULL;
ALTER TABLE ONLY public.promosi_kb
    ADD CONSTRAINT promosi_kb_diputus_oleh_fkey FOREIGN KEY (diputus_oleh) REFERENCES public.users(id) ON DELETE SET NULL;
