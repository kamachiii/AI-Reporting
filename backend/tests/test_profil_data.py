"""Profil data baca-saja (Fase 2.1): klasifikasi kolom, SQL profil lintas dialek, pembacaan hasil."""
import asyncio
from pathlib import Path

import pytest

from app.services import profil_data as pd
from app.services.database_source import SourceConfig, source_scope
from app.services.sql_guard import verify_sql

pytestmark = pytest.mark.contract

DIALEK = {"postgresql": "postgres", "clickhouse": "clickhouse", "sqlserver": "tsql", "mysql": "mysql"}


def _skema_pg():
    return {"tables": {
        "jual_unit": {"columns": [
            {"name": "nomor", "type": "character varying"},
            {"name": "tanggal", "type": "timestamp without time zone"},
            {"name": "tglupdate", "type": "timestamp without time zone"},
            {"name": "harga", "type": "numeric"},
            {"name": "qty", "type": "integer"},
            {"name": "batal", "type": "boolean"},
        ]},
        "referensi": {"columns": [{"name": "kode", "type": "text"}, {"name": "nama", "type": "text"}]},
    }}


def _skema_ch():
    return {"tables": {
        "Jual_Unit": {"columns": [
            {"name": "Nomor", "type": "String"},
            {"name": "Tanggal", "type": "Nullable(DateTime64(3))"},
            {"name": "TglUpdate", "type": "Nullable(DateTime64(3))"},
            {"name": "Harga", "type": "Nullable(Decimal(18, 2))"},
            {"name": "Qty", "type": "Int32"},
            {"name": "Batal", "type": "Nullable(Bool)"},
        ]},
        "Referensi": {"columns": [{"name": "Kode", "type": "String"}]},
    }}


@pytest.mark.parametrize("tipe,jenis", [
    ("timestamp without time zone", "tanggal"), ("Nullable(DateTime64(3))", "tanggal"), ("Nullable(Date32)", "tanggal"),
    ("datetime", "tanggal"), ("date", "tanggal"), ("datetime2", "tanggal"),
    ("numeric", "nominal"), ("Nullable(Decimal(18, 0))", "nominal"), ("double precision", "nominal"),
    ("Float64", "nominal"), ("money", "nominal"),
    ("boolean", "flag"), ("Nullable(Bool)", "flag"), ("bit", "flag"), ("LowCardinality(Nullable(Bool))", "flag"),
    ("integer", None), ("Int32", None), ("nvarchar", None), ("String", None), ("", None), (None, None),
])
def test_jenis_kolom_lintas_engine(tipe, jenis):
    assert pd.jenis_kolom(tipe) == jenis


def test_tanggal_utama_bukan_tanggal_audit():
    assert pd.tanggal_utama(["tglupdate", "createdate", "tanggal"]) == "tanggal"
    assert pd.tanggal_utama(["TglUpdate", "TglFaktur"]) == "TglFaktur"
    assert pd.tanggal_utama(["updated_at", "periode"]) == "periode"
    assert pd.tanggal_utama(["updated_at"]) == "updated_at"
    assert pd.tanggal_utama([]) is None


def test_kandidat_sama_untuk_skema_huruf_kecil_dan_campuran():
    pg = pd.kandidat_tabel(_skema_pg())
    ch = pd.kandidat_tabel(_skema_ch())
    assert [k["tabel"] for k in pg] == ["jual_unit"] and [k["tabel"] for k in ch] == ["Jual_Unit"]

    def bentuk(k):
        return {kunci: [x.lower() for x in k[kunci]] for kunci in ("tanggal", "nominal", "flag")} | {
            "utama": k["tanggal_utama"].lower()}
    assert bentuk(pg[0]) == bentuk(ch[0]) == {
        "tanggal": ["tanggal", "tglupdate"], "nominal": ["harga"], "flag": ["batal"], "utama": "tanggal"}


def test_revisi_berubah_bila_kolom_berubah():
    info = _skema_pg()["tables"]["jual_unit"]
    awal = pd.revisi_tabel(info)
    assert pd.revisi_tabel({"columns": list(reversed(info["columns"]))}) == awal
    ubah = {"columns": [dict(c, type="text") if c["name"] == "harga" else c for c in info["columns"]]}
    assert pd.revisi_tabel(ubah) != awal
    assert pd.revisi_tabel({"columns": info["columns"][:-1]}) != awal


@pytest.mark.parametrize("engine", sorted(DIALEK))
def test_sql_profil_lolos_verifier_keamanan_semua_engine(engine):
    skema = _skema_ch() if engine == "clickhouse" else _skema_pg()
    skema = {**skema, "db_engine": engine}
    struktur = pd.kandidat_tabel(skema)[0]
    with source_scope(SourceConfig(db_engine=engine, db_name="db")):
        daftar = pd.susun_sql_profil(struktur, DIALEK[engine])
        assert [j for j, _k, _s in daftar] == ["tabel", "nominal", "per_tahun", "flag"]
        for jenis, _kolom, sql in daftar:
            v = verify_sql(sql, skema)
            assert v["ok"], (engine, jenis, sql, v.get("reason"))


def _run(coro):
    return asyncio.run(coro)


def test_profil_satu_tabel_membaca_hasil_dan_mencatat_penolakan():
    struktur = pd.kandidat_tabel(_skema_pg())[0]
    hasil = {
        "tabel": {"columns": ["jumlah_baris", "t0_terisi", "t0_min", "t0_maks", "t1_terisi", "t1_min", "t1_maks"],
                  "rows": [[120, 118, "2022-01-03", "2023-12-30", 120, "2022-01-03", "2024-01-02"]]},
        "nominal": {"columns": ["n0_terisi", "n0_total", "n0_min", "n0_maks"], "rows": [[118, "9000.50", 1, 300]]},
        "per_tahun": {"columns": ["tahun", "jumlah", "n0_total"], "rows": [[2022, 50, 4000], [2023, 68, 5000.5]]},
    }
    dipanggil = []

    async def jalankan(pool, sql, schema_config, *, kb_forbidden=None):
        dipanggil.append(sql)
        if "GROUP BY" in sql and '"batal"' in sql:
            return {"verdict": {"ok": False, "gate": "explain", "reason": "biaya terlalu tinggi"}, "result": None}
        jenis = "per_tahun" if "GROUP BY" in sql else ("nominal" if "SUM" in sql else "tabel")
        return {"verdict": {"ok": True}, "result": hasil[jenis]}

    baris = _run(pd.profil_satu_tabel(struktur, pool_tenant=None, schema_config={}, kb_forbidden=[],
                                      dialect="postgres", jalankan=jalankan))
    per = {(b["jenis"], b["kolom"]): b for b in baris}
    assert per[("tabel", None)]["statistik"]["jumlah_baris"] == 120
    assert per[("tanggal", "tanggal")]["statistik"] == {"terisi": 118, "min": "2022-01-03", "maks": "2023-12-30"}
    assert per[("nominal", "harga")]["statistik"]["total"] == 9000.5
    assert per[("per_tahun", "tanggal")]["statistik"]["per_tahun"]["2023"] == {"jumlah": 68, "nominal": {"harga": 5000.5}}
    tolak = per[("flag", "batal")]
    assert tolak["status"] == "ditolak" and "biaya terlalu tinggi" in tolak["alasan"]
    assert len(dipanggil) == 4


def test_galat_eksekusi_dicatat_tanpa_menghentikan_profil():
    struktur = pd.kandidat_tabel(_skema_pg())[0]

    async def jalankan(pool, sql, schema_config, *, kb_forbidden=None):
        raise TimeoutError("lambat")

    baris = _run(pd.profil_satu_tabel(struktur, pool_tenant=None, schema_config={}, kb_forbidden=[],
                                      dialect="postgres", jalankan=jalankan))
    assert {b["status"] for b in baris} == {"galat"} and len(baris) == 4
    assert all("TimeoutError" in b["alasan"] and "lambat" not in b["alasan"] for b in baris)


@pytest.mark.parametrize("nilai,kunci", [(True, "true"), (False, "false"), (None, "null"), (1, "true"),
                                         (0, "false"), ("1", "true"), ("false", "false")])
def test_sebaran_flag_per_tahun(nilai, kunci):
    struktur = pd.kandidat_tabel(_skema_pg())[0]
    hasil = {"columns": ["tahun", "nilai", "jumlah"], "rows": [[2023, nilai, 5], [None, nilai, 2]]}
    [b] = pd.baca_hasil("flag", "batal", struktur, hasil)
    assert b["statistik"]["per_tahun"] == {"2023": {kunci: 5}, "null": {kunci: 2}}


def test_modul_tidak_memuat_nama_tabel_tenant():
    sumber = (Path(pd.__file__)).read_text(encoding="utf-8").lower()
    for nama in ("untt_", "srvt_", "untm_", "penjualan", "pembelian", "tst_01", "lcl_ch"):
        assert nama not in sumber, nama
