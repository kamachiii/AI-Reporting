"""Kelas dasar profil dialek. Modul lain bertanya ke atribut profil, bukan membandingkan nama engine.

Atribut perilaku bernilai bawaan PostgreSQL-netral; subkelas per engine hanya menimpa yang berbeda. Modul ini tidak
mengimpor `database_source` atau verifier supaya bisa dipakai keduanya tanpa siklus impor.
"""


class Dialek:
    # ---- identitas dan koneksi
    kode = ''                       # nilai db_engine
    nama = ''
    port = 0
    port_tanpa_tls = None           # port bawaan bila TLS dimatikan (ClickHouse HTTP)
    sqlglot = ''                    # nama dialek sqlglot
    driver = ''                     # modul Python driver
    skema_bawaan = None             # None: cakupan = nama database
    satu_database = False           # cakupan skema harus tepat [db_name]
    jenis_pool = 'adapter'          # asyncpg | adapter (aiomysql/pyodbc) | http (ClickHouse)
    odbc = False                    # koneksi lewat pyodbc (SQL Server)
    hostname_sertifikat = False     # server_hostname boleh diisi
    ca_file = True                  # ca_file boleh diisi
    skema_warisan = False           # snapshot/audit lama tanpa sidik hanya sah untuk engine ini

    # ---- aturan huruf (bawaan snapshot; kamus_nama dan verifier membaca exact_* dari SourceConfig)
    tabel_peka_huruf = True
    kolom_peka_huruf = False

    # ---- SQL
    kutip_buka = kutip_tutup = '"'
    sql_versi = 'SELECT version()'
    sintaks_prompt = ''
    boolean_asli = False            # TRUE/FALSE literal; selain itu 1/0
    template_asli = False           # SQL templat aplikasi (gaya PostgreSQL) dijalankan tanpa kompilasi
    rencana_xml = False             # EXPLAIN berupa SHOWPLAN XML

    # ---- verifier (gerbang keamanan membaca flag ini; nilainya sama dengan cabang engine sebelumnya)
    identifier_sqlglot = False      # kunci tabel/alias memakai normalisasi identifier sqlglot (kutip = peka huruf)
    nama_string_peka_huruf = False  # nama berupa teks dipertahankan persis
    kolom_ikut_snapshot = False     # kolom dibandingkan persis bila snapshot peka huruf
    alias_di_having = False         # alias proyeksi boleh dirujuk di HAVING
    fungsi_native = frozenset()     # fungsi anonim (huruf kecil) yang termasuk profil verifier
    fungsi_tahun_bulan = None       # (tahun, bulan) native bila YEAR/MONTH standar di luar profil verifier
    tolak_fungsi_tabel = False      # sumber tabel berupa fungsi ditolak
    tolak_settings_format = False   # klausa SETTINGS/FORMAT ditolak
    placeholder_posisional = False  # LIMIT tambahan perlu generator placeholder posisional

    # ---- kompilasi templat internal (SQL tepercaya aplikasi, bukan SQL AI)
    predikat_bit = False            # boolean jadi perbandingan bit = 1
    qualifikasi_skema = False       # tabel tanpa skema diberi skema bawaan
    perluas_alias_order = False     # alias agregat diperluas di ORDER BY (emulasi NULLS)

    def kutip(self, nama: str) -> str:
        if not isinstance(nama, str) or not nama or '\x00' in nama:
            raise ValueError('Identifier tidak valid')
        return self.kutip_buka + nama.replace(self.kutip_tutup, self.kutip_tutup * 2) + self.kutip_tutup

    def contoh_baris(self, tabel: str, n: int) -> str:
        return f'SELECT * FROM {tabel} LIMIT {int(n)}'

    def profil(self) -> dict:
        """Bentuk lama ENGINES[engine] (katalog engine admin)."""
        return {'name': self.nama, 'port': self.port, 'dialect': self.sqlglot, 'driver': self.driver,
                'schema': self.skema_bawaan}

    # ---- adapter (aiomysql/pyodbc)
    def sql_batas_waktu(self, milidetik: int):
        """(sql, parameter) batas waktu sesi; None bila diatur lewat driver."""
        return None

    def nomor_galat(self, error, args, errno):
        return errno

    def klasifikasi_galat(self, error, errno, kode: str) -> str:
        return kode

    def galat_konversi(self, errno) -> bool:
        """Nomor galat asli yang berarti konversi nilai gagal (selain SQLSTATE 22018)."""
        return False

    # ---- akun baca-saja (Fase 2.7)
    async def alasan_akun(self, conn, config) -> list[str]:
        """Alasan akun bukan SELECT-only; kosong bila adapter memeriksanya sendiri atau akun sesuai."""
        return []

    # ---- introspeksi skema
    introspeksi_sendiri = False     # adapter punya introspeksi lengkap (ClickHouse)

    def bind(self, n: int) -> str:
        return '%s'

    async def info_huruf(self, conn) -> tuple[bool, bool, str | None]:
        """(tabel_peka, kolom_peka, collation) dari server."""
        return self.tabel_peka_huruf, self.kolom_peka_huruf, None

    def sql_kolom_jenis(self, skema: str, database: str):
        """(sql kolom, sql jenis objek, argumen) dari information_schema."""
        akhiran = f' WHERE table_schema = {self.bind(1)} AND table_catalog = {self.bind(2)}'
        kolom = ('SELECT table_name,column_name,data_type,is_nullable,column_default,ordinal_position,'
                 'numeric_precision,numeric_scale,character_maximum_length,datetime_precision'
                 + self.kolom_tipe_asli + ' FROM information_schema.columns' + akhiran
                 + ' ORDER BY table_name,ordinal_position')
        return kolom, 'SELECT table_name,table_type FROM information_schema.tables' + akhiran, (skema, database)

    kolom_tipe_asli = ''

    @property
    def sql_kunci(self) -> str:
        return f'''SELECT tc.table_name,tc.constraint_name,tc.constraint_type,kcu.column_name,kcu.ordinal_position
                    FROM information_schema.table_constraints tc JOIN information_schema.key_column_usage kcu
                    ON tc.constraint_catalog=kcu.constraint_catalog AND tc.constraint_schema=kcu.constraint_schema
                    AND tc.constraint_name=kcu.constraint_name AND tc.table_name=kcu.table_name
                    WHERE tc.table_schema={self.bind(1)} AND tc.constraint_type IN ('PRIMARY KEY','UNIQUE')
                    ORDER BY tc.table_name,tc.constraint_name,kcu.ordinal_position'''

    sql_indeks = ''
    sql_fk = ''
