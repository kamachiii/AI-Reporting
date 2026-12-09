"""Profil ClickHouse (clickhouse_connect, HTTP). Kontrak akun baca-saja diperiksa adapter setiap transaksi."""
from app.services.dialek.dasar import Dialek


class ClickHouse(Dialek):
    kode = 'clickhouse'
    nama = 'ClickHouse'
    port = 8443
    port_tanpa_tls = 8123
    sqlglot = 'clickhouse'
    driver = 'clickhouse_connect'
    satu_database = True
    jenis_pool = 'http'
    introspeksi_sendiri = True
    kolom_peka_huruf = True
    nama_string_peka_huruf = True
    kolom_ikut_snapshot = True
    alias_di_having = True
    fungsi_native = frozenset({'toyear', 'tomonth', 'todate', 'tostartofmonth', 'formatdatetime'})
    fungsi_tahun_bulan = ('toYear', 'toMonth')
    tolak_fungsi_tabel = True
    tolak_settings_format = True
    placeholder_posisional = True
    sintaks_prompt = (
        'LIMIT, toYear/toMonth/toDate/toStartOfMonth/formatDateTime, backtick identifiers; use count/sum/CASE or '
        'supported native aggregates. '
        "Date bounds are plain literals ('2023-01-01') or toDate('2023-01-01'); toDateTime, toDateTime64, "
        'toStartOfYear, toString, now() and today() are outside the verifier profile and get rejected. '
        'Preserve NULLs and fact grain. No SETTINGS, FORMAT, external/table functions, system catalog queries or '
        'cross-database access')

    def nomor_galat(self, error, args, errno):
        kode = getattr(error, 'code', None)
        return kode if type(kode) is int else errno

    def klasifikasi_galat(self, error, errno, kode):
        if errno in {159, 160}:
            return 'query_timeout'
        if isinstance(error, PermissionError) or errno in {192, 193, 194, 195, 196, 197, 198, 497, 516}:
            return 'access_denied'
        if errno in {6, 47, 60, 62, 81, 184, 215}:
            return 'sql_invalid'
        if errno == 394:
            return 'query_cancelled'
        return kode

    def galat_konversi(self, errno) -> bool:
        return errno == 6
