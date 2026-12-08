"""Usulan definisi per domain (Fase 2.2): sama untuk skema huruf kecil dan campuran, SQL dampak lolos verifier."""
import asyncio
from pathlib import Path

import pytest

from app.services import usulan_definisi as ud
from app.services.database_source import SourceConfig, source_scope
from app.services.sql_guard import verify_sql

pytestmark = pytest.mark.contract

DIALEK = {"postgresql": "postgres", "clickhouse": "clickhouse", "sqlserver": "tsql", "mysql": "mysql"}


def _kol(nama, tipe):
    return {"name": nama, "type": tipe}


def _skema(gaya: str) -> dict:
    """Isi logis sama; gaya 'kecil' (PostgreSQL) atau 'campuran' (ClickHouse)."""
    c = (lambda s: s) if gaya == "campuran" else str.lower
    tgl = "timestamp without time zone" if gaya == "kecil" else "Nullable(DateTime64(3))"
    num = "numeric" if gaya == "kecil" else "Nullable(Decimal(18, 2))"
    flag = "boolean" if gaya == "kecil" else "Bool"
    teks = "character varying" if gaya == "kecil" else "String"
    tabel = {
        "UntT_Penjualan": [_kol("Nomor", teks), _kol("Tanggal", tgl), _kol("TglSimpan", tgl), _kol("TglPPN", tgl),
                           _kol("HJUnit", num), _kol("HJAkhir", num), _kol("Diskon", num), _kol("HJPPN", num),
                           _kol("Batal", flag), _kol("Retur", flag), _kol("Cetak", flag)],
        "UntT_LEGACY_Penjualan": [_kol("Nomor", teks), _kol("Tanggal", tgl), _kol("HJAkhir", num), _kol("Batal", flag)],
        "vw_UntT_Penjualan": [_kol("Nomor", teks), _kol("Tanggal", tgl), _kol("HJAkhir", num)],
        "UntT_PenjualanAccessories": [_kol("Nomor", teks), _kol("Tanggal", tgl), _kol("Total", num)],
        "UntT_Pembelian": [_kol("Nomor", teks), _kol("Tanggal", tgl), _kol("TglInvoice", tgl),
                           _kol("TglBatalInvoice", tgl), _kol("HPUnit", num), _kol("HPUnitKoreksi", num),
                           _kol("HPDPP", num), _kol("Batal", flag), _kol("Retur", flag), _kol("BatalInvoice", flag)],
        "SrvT_Faktur": [_kol("Nomor", teks), _kol("Tanggal", tgl), _kol("TglJtTempo", tgl), _kol("Total", num),
                        _kol("GrandTotal", num), _kol("PPN", num), _kol("Batal", flag)],
        "SrvT_FakturDetail": [_kol("Nomor", teks), _kol("Tanggal", tgl), _kol("Subtotal", num)],
        "SrvT_WO": [_kol("Nomor", teks), _kol("Tanggal", tgl), _kol("TglCloseWO", tgl),
                    _kol("TotalEstimasiBiaya", num), _kol("Batal", flag)],
        "Referensi": [_kol("Kode", teks), _kol("Nama", teks)],
    }
    return {"tables": {c(n): {"columns": [dict(k, name=c(k["name"])) for k in kol]} for n, kol in tabel.items()}}


def _ringkas(usulan: list[dict]) -> dict:
    hasil = {}
    for u in usulan:
        x = u["usulan"]
        if x is None:
            hasil[u["domain"]] = None
            continue
        hasil[u["domain"]] = {
            "tabel": x["tabel"].lower(), "tanggal": (x["kolom_tanggal"] or "").lower(),
            "nominal": (x["kolom_nominal"] or "").lower(),
            "filter": [f["kolom"].lower() for f in x["filter_wajib"]],
            "alt": [a["tabel"].lower() for a in u["alternatif_tabel"]]}
    return hasil


def test_usulan_sama_untuk_skema_huruf_kecil_dan_campuran():
    kecil = _ringkas(ud.susun_usulan(_skema("kecil")))
    campuran = _ringkas(ud.susun_usulan(_skema("campuran")))
    assert kecil == campuran


def test_usulan_domain_inti_dari_struktur_dan_nama():
    r = _ringkas(ud.susun_usulan(_skema("kecil")))
    assert r["penjualan_unit"]["tabel"] == "untt_penjualan"
    assert r["penjualan_unit"]["tanggal"] == "tanggal" and r["penjualan_unit"]["nominal"] == "hjakhir"
    assert r["penjualan_unit"]["filter"] == ["batal", "retur"]
    assert r["pembelian"] == {**r["pembelian"], "tabel": "untt_pembelian", "tanggal": "tglinvoice",
                              "nominal": "hpunit", "filter": ["batal", "retur"]}
    assert r["servis"]["tabel"] == "srvt_faktur" and r["servis"]["nominal"] == "grandtotal"
    assert r["servis"]["alt"][0] == "srvt_wo"
    assert r["stok"] is None


def test_salinan_view_dan_rincian_turun_peringkat():
    [u] = [x for x in ud.susun_usulan(_skema("kecil")) if x["domain"] == "penjualan_unit"]
    utama = u["usulan"]["skor"]
    skor = {a["tabel"]: a["skor"] for a in u["alternatif_tabel"]}
    assert set(skor) == {"untt_legacy_penjualan", "vw_untt_penjualan", "untt_penjualanaccessories"}
    assert all(v < utama for v in skor.values())
    assert ud.skor_tabel("untt_legacy_penjualan", "penjualan_unit")[0] < ud.skor_tabel(
        "untt_penjualan", "penjualan_unit")[0] - 5
    assert ud.skor_tabel("vw_untt_penjualan", "penjualan_unit")[0] < ud.skor_tabel(
        "untt_penjualan", "penjualan_unit")[0] - 5


def test_profil_menurunkan_tabel_kosong_dan_mengisi_null_flag():
    skema = _skema("kecil")
    profil = [
        {"tabel": "untt_penjualan", "kolom": None, "jenis": "tabel", "status": "ok", "basi": False,
         "statistik": {"jumlah_baris": 0}},
        {"tabel": "untt_penjualanaccessories", "kolom": None, "jenis": "tabel", "status": "ok", "basi": False,
         "statistik": {"jumlah_baris": 900}},
        {"tabel": "srvt_faktur", "kolom": None, "jenis": "tabel", "status": "ok", "basi": False,
         "statistik": {"jumlah_baris": 500}},
        {"tabel": "srvt_faktur", "kolom": "batal", "jenis": "flag", "status": "ok", "basi": False,
         "statistik": {"per_tahun": {"2023": {"true": 3, "false": 90, "null": 7}}}},
        {"tabel": "srvt_wo", "kolom": None, "jenis": "tabel", "status": "ok", "basi": True,
         "statistik": {"jumlah_baris": 10 ** 6}},
    ]
    hasil = {u["domain"]: u for u in ud.susun_usulan(skema, profil)}
    assert hasil["penjualan_unit"]["usulan"]["tabel"] == "untt_penjualanaccessories"
    servis = hasil["servis"]["usulan"]
    assert servis["tabel"] == "srvt_faktur" and servis["keyakinan"] == "tinggi"
    [batal] = servis["filter_wajib"]
    assert batal["sebaran"] == {"true": 3, "false": 90, "null": 7} and batal["arti_null"] == "perlu_dipilih"
    assert [p["operator"] for p in batal["pilihan_null"]] == ["bukan_benar", "="]
    assert "srvt_wo" in hasil["servis"]["perlu_profil"]


@pytest.mark.parametrize("engine", sorted(DIALEK))
def test_sql_dampak_dan_contoh_lolos_verifier_semua_engine(engine):
    skema = {**_skema("campuran" if engine == "clickhouse" else "kecil"), "db_engine": engine}
    x = ud.susun_usulan(skema)[0]["usulan"]
    pilihan = ud.periksa_pilihan({k: x[k] for k in ("tabel", "kolom_tanggal", "kolom_nominal", "filter_wajib")},
                                 skema)
    info = skema["tables"][pilihan["tabel"]]
    kolom = ud.kolom_contoh(pilihan, info)
    with source_scope(SourceConfig(db_engine=engine, db_name="db")):
        d = DIALEK[engine]
        for sql in (ud.susun_sql_dampak(pilihan, d), ud.susun_sql_contoh(pilihan, kolom, d, sah=True),
                    ud.susun_sql_contoh(pilihan, kolom, d, sah=False)):
            v = verify_sql(sql, skema)
            assert v["ok"], (engine, sql, v.get("reason"))


def test_periksa_pilihan_menolak_kolom_salah_jenis():
    skema = _skema("kecil")
    with pytest.raises(ValueError, match="bukan kolom tanggal"):
        ud.periksa_pilihan({"tabel": "untt_penjualan", "kolom_tanggal": "hjakhir"}, skema)
    with pytest.raises(ValueError, match="tidak ada"):
        ud.periksa_pilihan({"tabel": "tidak_ada", "kolom_tanggal": "tanggal"}, skema)
    with pytest.raises(ValueError, match="Operator"):
        ud.periksa_pilihan({"tabel": "untt_penjualan", "kolom_tanggal": "tanggal",
                            "filter_wajib": [{"kolom": "batal", "operator": "in"}]}, skema)
    p = ud.periksa_pilihan({"tabel": "UNTT_PENJUALAN", "kolom_tanggal": "TANGGAL",
                            "filter_wajib": [{"kolom": "batal", "operator": "=", "nilai": False}]}, skema)
    assert p == {"tabel": "untt_penjualan", "kolom_tanggal": "tanggal", "kolom_nominal": None,
                 "filter_wajib": [{"kolom": "batal", "operator": "=", "nilai": False}]}


def test_hitung_dampak_membaca_hasil_dan_penolakan():
    skema = _skema("kecil")
    pilihan = ud.periksa_pilihan({"tabel": "untt_penjualan", "kolom_tanggal": "tanggal", "kolom_nominal": "hjakhir",
                                  "filter_wajib": [{"kolom": "batal"}]}, skema)

    async def jalankan(pool, sql, schema_config, *, kb_forbidden=None):
        if "GROUP BY" in sql:
            return {"verdict": {"ok": True}, "result": {
                "columns": ["tahun", "jumlah_semua", "jumlah_sah", "nominal_semua", "nominal_sah"],
                "rows": [[2023, 2774, 2695, "146176885232", "141858487432"]]}}
        if "NOT (" in sql:
            return {"verdict": {"ok": False, "gate": "explain", "reason": "biaya"}, "result": None}
        return {"verdict": {"ok": True}, "result": {"columns": ["nomor"], "rows": [["A1"]]}}

    hasil = asyncio.run(ud.hitung_dampak(pilihan, skema=skema, pool_tenant=None, kb_forbidden=[],
                                         dialect="postgres", jalankan=jalankan))
    assert hasil["dampak"] == {"2023": {"jumlah_semua": 2774, "jumlah_sah": 2695, "nominal_semua": 146176885232,
                                        "nominal_sah": 141858487432}}
    assert hasil["contoh_sah"]["baris"] == [["A1"]]
    assert hasil["contoh_dibuang"]["status"] == "ditolak"


def test_modul_tidak_memuat_nama_tabel_tenant():
    sumber = Path(ud.__file__).read_text(encoding="utf-8").lower()
    for nama in ("untt_", "srvt_", "untm_", "srvm_", "tst_01", "lcl_ch", "hjakhir", "hpunit", "tglinvoice"):
        assert nama not in sumber, nama
