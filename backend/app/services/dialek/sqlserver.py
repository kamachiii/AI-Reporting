"""Profil SQL Server (pyodbc). Cek akun SELECT-only dan SHOWPLAN dijalankan adapter setiap transaksi baca."""
import re

from app.services.dialek.dasar import Dialek


class SqlServer(Dialek):
    kode = 'sqlserver'
    nama = 'SQL Server'
    port = 1433
    sqlglot = 'tsql'
    driver = 'pyodbc'
    skema_bawaan = 'dbo'
    odbc = True
    hostname_sertifikat = True
    ca_file = False                 # trust store sistem operasi
    tabel_peka_huruf = False
    kutip_buka, kutip_tutup = '[', ']'
    sql_versi = "SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(128))"
    rencana_xml = True
    kolom_ikut_snapshot = True
    predikat_bit = True
    qualifikasi_skema = True
    perluas_alias_order = True
    sintaks_prompt = ('TOP or OFFSET/FETCH, YEAR/MONTH/CAST AS date, square-bracket identifiers, bit=0/1; no ILIKE, '
                      'LIMIT, :: casts, DATE_TRUNC, EXTRACT or GENERATE_SERIES')

    def contoh_baris(self, tabel, n):
        return f'SELECT TOP {int(n)} * FROM {tabel}'

    def nomor_galat(self, error, args, errno):
        if len(args) > 1:
            kode = re.findall(r'\((\d+)\)', str(args[1]))
            return int(kode[-1]) if kode else None
        return errno

    def bind(self, n):
        return '?'

    async def info_huruf(self, conn):
        collation = await conn.fetchval("SELECT CAST(DATABASEPROPERTYEX(DB_NAME(),'Collation') AS nvarchar(128))")
        # Bit 1 comparison-style SQL Server berarti IgnoreCase.
        gaya = await conn.fetchval("SELECT CAST(COLLATIONPROPERTY(CAST(DATABASEPROPERTYEX(DB_NAME(),'Collation') "
                                   "AS nvarchar(128)),'ComparisonStyle') AS int)")
        peka = not bool(int(gaya or 0) & 1)
        return peka, peka, collation

    def sql_kolom_jenis(self, skema, database):
        from app.services.sqlserver_catalog import COLUMNS_SQL, KINDS_SQL
        return COLUMNS_SQL, KINDS_SQL, (skema, database)

    @property
    def sql_kunci(self):
        from app.services.sqlserver_catalog import KEYS_SQL
        return KEYS_SQL

    sql_indeks = '''SELECT t.name AS table_name,i.name AS index_name,c.name AS column_name,ic.key_ordinal AS ordinal_position
                        FROM sys.indexes i JOIN sys.tables t ON t.object_id=i.object_id
                        JOIN sys.schemas s ON s.schema_id=t.schema_id
                        JOIN sys.index_columns ic ON ic.object_id=i.object_id AND ic.index_id=i.index_id
                        JOIN sys.columns c ON c.object_id=ic.object_id AND c.column_id=ic.column_id
                        WHERE s.name=? AND i.is_unique=1 AND i.is_disabled=0 AND i.is_hypothetical=0
                        AND i.has_filter=0 AND ic.key_ordinal>0 ORDER BY t.name,i.name,ic.key_ordinal'''
    sql_fk = '''SELECT pt.name AS table_name,pc.name AS column_name,rs.name AS ref_schema,rt.name AS ref_table,
                        rc.name AS ref_column,fk.name AS constraint_name,fkc.constraint_column_id AS ordinal_position
                        FROM sys.foreign_key_columns fkc JOIN sys.foreign_keys fk ON fk.object_id=fkc.constraint_object_id
                        JOIN sys.tables pt ON pt.object_id=fkc.parent_object_id JOIN sys.schemas ps ON ps.schema_id=pt.schema_id
                        JOIN sys.columns pc ON pc.object_id=pt.object_id AND pc.column_id=fkc.parent_column_id
                        JOIN sys.tables rt ON rt.object_id=fkc.referenced_object_id JOIN sys.schemas rs ON rs.schema_id=rt.schema_id
                        JOIN sys.columns rc ON rc.object_id=rt.object_id AND rc.column_id=fkc.referenced_column_id
                        WHERE ps.name=? ORDER BY fk.name,fkc.constraint_column_id'''
