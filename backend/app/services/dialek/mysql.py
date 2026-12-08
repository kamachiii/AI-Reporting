"""Profil MySQL dan MariaDB (aiomysql). Keduanya memakai dialek sqlglot mysql; MariaDB punya generator sendiri."""
import re

from app.services.dialek.dasar import Dialek

# Fase 2.7: hak dibaca dari SHOW GRANTS akun saat ini; hanya hak baca yang diterima.
HAK_BACA = frozenset({'SELECT', 'SHOW VIEW', 'USAGE', 'SHOW DATABASES'})
HAK_TULIS = frozenset({
    'INSERT', 'UPDATE', 'DELETE', 'CREATE', 'DROP', 'ALTER', 'INDEX', 'CREATE VIEW', 'CREATE TEMPORARY TABLES',
    'TRIGGER', 'EVENT', 'CREATE ROUTINE', 'ALTER ROUTINE', 'EXECUTE', 'REFERENCES', 'LOCK TABLES',
    'DELETE HISTORY', 'FILE'})
_POLA_GRANT = re.compile(r'^GRANT\s+(?P<hak>.+?)\s+ON\s+(?P<objek>.+?)\s+TO\s+', re.I | re.S)


def alasan_hak_mysql(grants, peran_aktif=None) -> list[str]:
    """Alasan akun MySQL/MariaDB bukan SELECT-only, dari baris SHOW GRANTS dan CURRENT_ROLE()."""
    alasan = []

    def tambah(nama):
        if nama not in alasan:
            alasan.append(nama)

    for baris in grants:
        teks = ' '.join(str(baris).split())
        if re.search(r'\bWITH\s+GRANT\s+OPTION\b', teks, re.I):
            tambah('grant option')
        cocok = _POLA_GRANT.match(teks)
        if not cocok:
            continue  # GRANT `peran` TO akun: hak peran hanya berlaku bila aktif (diperiksa lewat CURRENT_ROLE).
        hak = re.sub(r'\([^)]*\)', '', cocok['hak'])
        global_ = cocok['objek'].replace('`', '').strip() == '*.*'
        for h in (x.strip().upper() for x in hak.split(',') if x.strip()):
            if h in HAK_BACA:
                continue
            if h in {'ALL', 'ALL PRIVILEGES', 'SUPER'}:
                tambah('superuser' if global_ or h == 'SUPER' else 'izin tulis')
            elif h in HAK_TULIS:
                tambah('izin tulis')
            else:
                tambah('hak administrasi')
    if peran_aktif and str(peran_aktif).strip().upper() not in {'NONE', ''}:
        tambah('peran aktif')
    return alasan


class MySQL(Dialek):
    kode = 'mysql'
    nama = 'MySQL'
    port = 3306
    sqlglot = 'mysql'
    driver = 'aiomysql'
    satu_database = True
    kutip_buka = kutip_tutup = '`'
    alias_di_having = True
    sintaks_prompt = ('LIMIT, YEAR/MONTH/DATE, backtick identifiers; use LOWER(column) LIKE LOWER(pattern) when '
                      'case-insensitive matching is required')
    kolom_tipe_asli = ',column_type AS native_type'

    def sql_batas_waktu(self, milidetik):
        return 'SET SESSION MAX_EXECUTION_TIME = %s', int(milidetik)

    async def alasan_akun(self, conn, config) -> list[str]:
        grants = [next(iter(r.values())) for r in await conn.fetch('SHOW GRANTS') if r]
        return alasan_hak_mysql(grants, await conn.fetchval('SELECT CURRENT_ROLE()'))

    async def info_huruf(self, conn):
        return int(await conn.fetchval('SELECT @@lower_case_table_names')) == 0, False, None

    def sql_kolom_jenis(self, skema, database):
        akhiran = ' WHERE table_schema = %s'
        kolom = ('SELECT table_name,column_name,data_type,is_nullable,column_default,ordinal_position,'
                 'numeric_precision,numeric_scale,character_maximum_length,datetime_precision'
                 + self.kolom_tipe_asli + ' FROM information_schema.columns' + akhiran
                 + ' ORDER BY table_name,ordinal_position')
        return kolom, 'SELECT table_name,table_type FROM information_schema.tables' + akhiran, (skema,)

    sql_indeks = '''SELECT table_name,index_name,column_name,seq_in_index AS ordinal_position
                        FROM information_schema.statistics WHERE table_schema=%s AND non_unique=0
                        ORDER BY table_name,index_name,seq_in_index'''
    sql_fk = '''SELECT table_name,column_name,referenced_table_schema AS ref_schema,referenced_table_name AS ref_table,
                        referenced_column_name AS ref_column,constraint_name,ordinal_position FROM information_schema.key_column_usage
                        WHERE table_schema=%s AND referenced_table_name IS NOT NULL ORDER BY constraint_name,ordinal_position'''


class MariaDB(MySQL):
    kode = 'mariadb'
    nama = 'MariaDB'
    perluas_alias_order = True

    def sql_batas_waktu(self, milidetik):
        return 'SET SESSION max_statement_time = %s', milidetik / 1000
