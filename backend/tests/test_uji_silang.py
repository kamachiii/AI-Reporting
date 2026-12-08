"""Konfirmasi usulan dan uji silang dataset (Fase 2.3)."""
import asyncio

import pytest

from app.services import katalog_definisi as kd
from app.services import uji_silang
from app.services import usulan_definisi as ud
from app.services.database_source import SourceConfig, source_scope
from app.services.katalog_runtime import katalog_dari_skema
from app.services.sql_guard import verify_sql
from tests.test_usulan_definisi import DIALEK, _skema

pytestmark = pytest.mark.contract


def _baris(**isi):
    dasar = {"tahun": 2023, "jumlah_dataset": 2695, "nominal_dataset": 141858487432.0,
             "jumlah_pembanding": None, "nominal_pembanding": None, "penjelasan": None}
    return uji_silang.status_baris({**dasar, **isi})


def test_status_baris():
    assert _baris()["status"] == "belum_diisi"
    b = _baris(jumlah_pembanding=2695, nominal_pembanding=141858487432.4)
    assert b["status"] == "cocok" and b["selisih_jumlah"] == 0
    b = _baris(jumlah_pembanding=2695, nominal_pembanding=141858487430)
    assert b["status"] == "selisih" and b["selisih_nominal"] == 2.0
    b = _baris(jumlah_pembanding=2700)
    assert b["status"] == "selisih" and b["selisih_jumlah"] == -5
    assert _baris(jumlah_pembanding=2700, penjelasan="  laporan pakai tanggal SPK ")["status"] == "dijelaskan"
    assert _baris(jumlah_pembanding=2700, penjelasan="   ")["status"] == "selisih"
    # Hanya nominal yang diisi tetap dihitung.
    assert _baris(nominal_pembanding=141858487432)["status"] == "cocok"


def test_pilih_metrik_nominal():
    metrik = [{"kode": "jumlah_transaksi", "satuan": "unit", "aditif": True, "status": "draf"},
              {"kode": "z_rupiah", "satuan": "rupiah", "aditif": True, "status": "disahkan"},
              {"kode": "a_rupiah", "satuan": "rupiah", "aditif": True, "status": "draf"},
              {"kode": "rata", "satuan": "rupiah", "aditif": False, "status": "disahkan"}]
    assert uji_silang.pilih_metrik_nominal(metrik, None)["kode"] == "z_rupiah"
    assert uji_silang.pilih_metrik_nominal(metrik, "a_rupiah")["kode"] == "a_rupiah"
    assert uji_silang.pilih_metrik_nominal(metrik[:1], None) is None
    with pytest.raises(ValueError, match="tidak ada"):
        uji_silang.pilih_metrik_nominal(metrik, "tidak_ada")


def _definisi(engine: str):
    skema = {**_skema("campuran" if engine == "clickhouse" else "kecil"), "db_engine": engine}
    x = ud.susun_usulan(skema)[0]["usulan"]
    pilihan = ud.periksa_pilihan({k: x[k] for k in ("tabel", "kolom_tanggal", "kolom_nominal", "filter_wajib")},
                                 skema)
    dataset, metrik = ud.payload_konfirmasi("penjualan_unit", pilihan, kode="jual_valid")
    definisi = kd.periksa_dataset(dataset, katalog_dari_skema(skema["tables"]), DIALEK[engine])
    return skema, pilihan, dataset, metrik, definisi


def test_payload_konfirmasi_memakai_nama_kolom_dataset():
    _skema_, pilihan, dataset, metrik, _d = _definisi("clickhouse")
    assert pilihan["tabel"] == "UntT_Penjualan"
    assert dataset["sumber_sql_from"] == "UntT_Penjualan"
    assert dataset["kolom_tanggal"] == "tanggal"
    assert dataset["domain"] == "penjualan_unit"
    assert {f["kolom"] for f in dataset["filter_wajib"]} <= {"batal", "retur"}
    assert [(m["kode"], m["ekspresi"], m["satuan"]) for m in metrik] == [
        ("jumlah_transaksi", "COUNT(*)", "unit"), ("total_nominal", "SUM(hjakhir)", "rupiah")]
    with pytest.raises(ValueError, match="Domain"):
        ud.payload_konfirmasi("keuangan", pilihan)


def test_payload_konfirmasi_tanpa_nominal_hanya_metrik_jumlah():
    _d, metrik = ud.payload_konfirmasi("stok", {"tabel": "t", "kolom_tanggal": "Tgl", "kolom_nominal": None})
    assert [m["kode"] for m in metrik] == ["jumlah_transaksi"]


@pytest.mark.parametrize("engine", sorted(DIALEK))
def test_sql_tahun_lolos_verifier_semua_engine(engine):
    """Regresi: ClickHouse peka huruf; kualifikasi kolom harus memakai nama tabel persis (`UntT_Penjualan`)."""
    skema, _p, _ds, metrik, definisi = _definisi(engine)
    d = DIALEK[engine]
    sql = uji_silang.susun_sql_tahun(definisi, {**metrik[1]}, 2023, d)
    assert "'2023-01-01'" in sql and "'2024-01-01'" in sql
    if engine == "clickhouse":
        assert "UntT_Penjualan.Nomor" in sql and "untt_penjualan." not in sql
    with source_scope(SourceConfig(db_engine=engine, db_name="db")):
        v = verify_sql(sql, skema)
    assert v["ok"], (engine, sql, v.get("reason"))


def test_sql_dataset_memakai_alias_persis_seperti_ditulis():
    skema = {**_skema("campuran"), "db_engine": "clickhouse"}
    katalog = katalog_dari_skema(skema["tables"])
    definisi = kd.periksa_dataset({"kode": "jual", "nama": "Jual", "grain": "satu faktur",
                                   "sumber_sql_from": "UntT_Penjualan AS Jual"}, katalog, "clickhouse")
    sql = kd.susun_sql_dataset(definisi, "clickhouse")
    assert "Jual.Nomor AS nomor" in sql
    with source_scope(SourceConfig(db_engine="clickhouse", db_name="db")):
        assert verify_sql(sql, skema)["ok"]


def test_sql_tahun_butuh_kolom_tanggal():
    _s, _p, _ds, _m, definisi = _definisi("postgresql")
    with pytest.raises(ValueError, match="kolom tanggal"):
        uji_silang.susun_sql_tahun({**definisi, "kolom_tanggal": None}, None, 2023, "postgres")


def test_hitung_dataset_membaca_hasil_dan_penolakan(monkeypatch):
    skema, _p, dataset, metrik, _d = _definisi("postgresql")
    katalog = katalog_dari_skema(skema["tables"])

    async def konteks_tenant(_pool, _id):
        return {"db_engine": "postgresql", "db_name": "db"}, skema, skema, []

    async def konteks_sumber(_pool, _id):
        return katalog, "postgres"

    class Pool:
        async def get_pool(self, _tenant):
            return object()

    monkeypatch.setattr(uji_silang.pd, "_konteks_tenant", konteks_tenant)
    monkeypatch.setattr(uji_silang.katalog_data, "konteks_sumber", konteks_sumber)
    monkeypatch.setattr("app.services.database_source.source_from_tenant",
                        lambda t: SourceConfig(db_engine="postgresql", db_name="db"))
    dikirim = []

    async def jalankan(pool, sql, schema_config, *, kb_forbidden=None):
        dikirim.append(sql)
        return {"verdict": {"ok": True}, "result": {"columns": ["jumlah", "nominal"], "rows": [[2695, "141858487432"]]}}

    data = {**dataset, "db_connection_id": 1}
    jumlah, nominal = asyncio.run(uji_silang._hitung_dataset(None, data, metrik[1], 2023, pool_manager=Pool(),
                                                             jalankan=jalankan))
    assert (jumlah, str(nominal)) == (2695, "141858487432")
    assert "COALESCE" in dikirim[0]

    async def tolak(pool, sql, schema_config, *, kb_forbidden=None):
        return {"verdict": {"ok": False, "gate": "whitelist", "reason": "kolom tidak dikenal"}, "result": None}

    with pytest.raises(ValueError, match="verifier menolak"):
        asyncio.run(uji_silang._hitung_dataset(None, data, metrik[1], 2023, pool_manager=Pool(), jalankan=tolak))
