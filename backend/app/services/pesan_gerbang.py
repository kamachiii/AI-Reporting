"""Penyusun pesan tolakan gerbang bentuk hasil yang menyebut perbaikan konkret.

Korpus TST_01 (10 Des 2026): 66 dari 82 tolakan yang tidak bisa ditindaklanjuti (`mutu_pesan_gerbang`) berasal dari
tiga pesan yang hanya menyebut kesalahan: ranking N, perbandingan tahun, dan dimensi bulan. Model menebak perbaikan
dan sering ditolak lagi. Awal kalimat dipertahankan (audit dan tes mencocokkannya); contoh fragmen ditulis dalam
dialek sumber aktif. Modul ini sengaja tanpa impor modul gerbang supaya tidak menambah siklus impor.
"""
from __future__ import annotations

from sqlglot import exp

_KOLOM_TANGGAL = ("tanggal", "tgl")


def _dialek() -> str:
    from app.services.database_source import current_dialect
    return current_dialect()


def _kolom_tanggal(sql: str) -> str:
    """Kolom tanggal pertama di SQL (mis. `tglinvoice`), atau `tanggal` bila tidak ditemukan."""
    import sqlglot
    try:
        tree = sqlglot.parse_one(sql or "", read=_dialek())
    except (sqlglot.errors.ParseError, sqlglot.errors.TokenError):  # pesan tetap disusun dengan nama umum
        return "tanggal"
    for kolom in tree.find_all(exp.Column):
        if kolom.name.casefold().startswith(_KOLOM_TANGGAL):
            return kolom.name
    return "tanggal"


def _bagian_waktu(kolom: str, bagian: str) -> str:
    from app.services.dialek import dari_sqlglot
    dialek = _dialek()
    native = dari_sqlglot(dialek).fungsi_tahun_bulan
    node = exp.column(kolom)
    if native:
        ekspr = exp.Anonymous(this=native[0 if bagian == "tahun" else 1], expressions=[node])
    else:
        ekspr = (exp.Year if bagian == "tahun" else exp.Month)(this=node)
    return ekspr.sql(dialect=dialek)


def ranking_belum_diterapkan(count) -> str:
    contoh = exp.select("kelompok", "metrik").from_("t").order_by("metrik DESC").limit(int(count)).sql(
        dialect=_dialek())
    return (f"Ranking {count} yang diminta belum diterapkan. Gunakan batas ranking yang sesuai, bukan cap tampilan "
            f"500: urutkan menurut ukuran yang diminta lalu batasi {count} kelompok, mis. `{contoh}` (per periode: "
            f"fungsi peringkat dengan PARTITION BY periode dan filter peringkat <= {count}). Pada tanya_katalog: isi "
            f"`urut` dengan metrik yang diminta dan `batas` = {count}.")


def perbandingan_tahun(years, sql: str) -> str:
    tahun = _bagian_waktu(_kolom_tanggal(sql), "tahun")
    return ("perbandingan harus mempertahankan setiap tahun yang diminta "
            f"({', '.join(map(str, years))}) sebagai baris tahun atau kolom metrik terpisah; jangan gabungkan "
            f"beberapa tahun menjadi satu total. Tambahkan `{tahun} AS tahun` ke SELECT dan GROUP BY, atau satu "
            "kolom metrik bersyarat per tahun.")


def dimensi_bulan(sql: str) -> str:
    kolom = _kolom_tanggal(sql)
    return (f"SQL harus mengembalikan dimensi bulan yang diminta: tambahkan `{_bagian_waktu(kolom, 'tahun')} AS "
            f"tahun, {_bagian_waktu(kolom, 'bulan')} AS bulan` ke SELECT dan GROUP BY.")
