"""Profil PostgreSQL (asyncpg). Engine asal platform: templat aplikasi ditulis dalam dialek ini."""
from app.services.dialek.dasar import Dialek

# Review 1.19 / Fase 2.7: verifier SQL menjaga baca-saja, tapi akun superuser atau berizin tulis tetap memperbesar
# dampak bila ada celah. Probe melaporkan hak berlebih; konfigurasi baru dengan akun seperti ini ditolak.
SQL_HAK_AKUN = """
SELECT r.rolsuper, r.rolcreaterole, r.rolcreatedb, r.rolbypassrls,
       EXISTS (
         SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE c.relkind IN ('r', 'p') AND n.nspname = ANY($1::text[])
           AND (has_table_privilege(c.oid, 'INSERT') OR has_table_privilege(c.oid, 'UPDATE')
                OR has_table_privilege(c.oid, 'DELETE') OR has_table_privilege(c.oid, 'TRUNCATE')
                OR has_table_privilege(c.oid, 'TRIGGER'))
       ) AS bisa_tulis,
       EXISTS (
         SELECT 1 FROM pg_namespace n WHERE n.nspname = ANY($1::text[]) AND has_schema_privilege(n.oid, 'CREATE')
       ) AS bisa_buat
FROM pg_roles r WHERE r.rolname = current_user
"""


def alasan_hak_berlebih(baris) -> list[str]:
    if not baris:
        return []
    alasan = [nama for kolom, nama in (('rolsuper', 'superuser'), ('rolcreaterole', 'createrole'),
                                       ('rolcreatedb', 'createdb'), ('rolbypassrls', 'bypassrls'))
              if baris[kolom]]
    if baris['bisa_tulis']:
        alasan.append('izin tulis tabel')
    if baris.get('bisa_buat'):
        alasan.append('izin CREATE skema')
    return alasan


class PostgreSQL(Dialek):
    kode = 'postgresql'
    nama = 'PostgreSQL'
    port = 5432
    sqlglot = 'postgres'
    driver = 'asyncpg'
    skema_bawaan = 'public'
    jenis_pool = 'asyncpg'
    skema_warisan = True
    kolom_peka_huruf = True
    boolean_asli = True
    template_asli = True
    identifier_sqlglot = True
    sintaks_prompt = 'LIMIT, EXTRACT, ILIKE, TRUE/FALSE'

    async def alasan_akun(self, conn, config) -> list[str]:
        if not hasattr(conn, 'fetchrow'):  # bukan koneksi asyncpg (adapter tidak punya fetchrow)
            return []
        return alasan_hak_berlebih(await conn.fetchrow(SQL_HAK_AKUN, config.db_schemas or ['public']))

    def bind(self, n: int) -> str:
        return f'${n}'

    async def info_huruf(self, conn):
        return True, True, None

    sql_kunci = '''SELECT t.relname AS table_name,c.conname AS constraint_name,
                        CASE c.contype WHEN 'p' THEN 'PRIMARY KEY' ELSE 'UNIQUE' END AS constraint_type,
                        a.attname AS column_name,k.ordinality AS ordinal_position
                        FROM pg_catalog.pg_constraint c JOIN pg_catalog.pg_class t ON t.oid=c.conrelid
                        JOIN pg_catalog.pg_namespace s ON s.oid=t.relnamespace
                        CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY k(attnum,ordinality)
                        JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=k.attnum
                        WHERE s.nspname=$1 AND c.contype IN ('p','u') AND has_table_privilege(t.oid,'SELECT')
                        ORDER BY t.relname,c.conname,k.ordinality'''

    # Indeks unik mandiri tidak selalu muncul sebagai constraint UNIQUE. Indeks parsial/ekspresi bukan kunci baris.
    sql_indeks = '''SELECT t.relname AS table_name,i.relname AS index_name,a.attname AS column_name,k.ordinality AS ordinal_position
                        FROM pg_catalog.pg_index x JOIN pg_catalog.pg_class t ON t.oid=x.indrelid
                        JOIN pg_catalog.pg_class i ON i.oid=x.indexrelid JOIN pg_catalog.pg_namespace s ON s.oid=t.relnamespace
                        CROSS JOIN LATERAL unnest(x.indkey) WITH ORDINALITY k(attnum,ordinality)
                        JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=k.attnum
                        WHERE s.nspname=$1 AND x.indisunique AND x.indisvalid AND x.indisready
                        AND x.indpred IS NULL AND x.indexprs IS NULL AND k.ordinality<=x.indnkeyatts
                        AND has_table_privilege(t.oid,'SELECT') ORDER BY t.relname,i.relname,k.ordinality'''

    # information_schema.referential_constraints menyembunyikan FK dari peran SELECT-only; pg_catalog memberikan
    # pasangan fisik yang sama tanpa hak tulis/REFERENCES.
    sql_fk = '''SELECT t.relname AS table_name,a.attname AS column_name,rs.nspname AS ref_schema,
                        rt.relname AS ref_table,ra.attname AS ref_column,c.conname AS constraint_name,
                        pair.ordinality AS ordinal_position FROM pg_catalog.pg_constraint c
                        JOIN pg_catalog.pg_class t ON t.oid=c.conrelid
                        JOIN pg_catalog.pg_namespace s ON s.oid=t.relnamespace
                        JOIN pg_catalog.pg_class rt ON rt.oid=c.confrelid
                        JOIN pg_catalog.pg_namespace rs ON rs.oid=rt.relnamespace
                        CROSS JOIN LATERAL unnest(c.conkey,c.confkey) WITH ORDINALITY pair(attnum,refattnum,ordinality)
                        JOIN pg_catalog.pg_attribute a ON a.attrelid=t.oid AND a.attnum=pair.attnum
                        JOIN pg_catalog.pg_attribute ra ON ra.attrelid=rt.oid AND ra.attnum=pair.refattnum
                        WHERE c.contype='f' AND s.nspname=$1 AND has_table_privilege(t.oid,'SELECT')
                        ORDER BY c.conname,pair.ordinality'''
