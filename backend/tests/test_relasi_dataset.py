"""Relasi resmi antar dataset (Fase 2.4): usulan, SQL bukti lintas engine, dan kesimpulan bukti."""
import asyncio

import pytest

from app.services import katalog_definisi as kd
from app.services import relasi_dataset as rd
from app.services.database_source import SourceConfig, source_scope
from app.services.katalog_runtime import katalog_dari_skema
from app.services.sql_guard import verify_sql

pytestmark = pytest.mark.contract

DIALEK = {"postgresql": "postgres", "clickhouse": "clickhouse", "sqlserver": "tsql", "mysql": "mysql"}


def _skema(engine: str) -> dict:
    campuran = engine == "clickhouse"
    c = (lambda s: s) if campuran else str.lower
    teks = "String" if campuran else "character varying"
    tgl = "Nullable(DateTime64(3))" if campuran else "timestamp without time zone"
    num = "Nullable(Decimal(18, 2))" if campuran else "numeric"
    flag = "Bool" if campuran else "boolean"
    tabel = {
        "UntT_Penjualan": ([("Nomor", teks), ("Tanggal", tgl), ("Kode_Customer", teks), ("HJAkhir", num),
                            ("Batal", flag), ("UserBatal", teks)], ["Nomor"]),
        "GlbM_Customer": ([("Kode", teks), ("Nama", teks), ("Kota", teks), ("UserBatal", teks)], ["Kode"]),
        "SrvT_WO": ([("Nomor", teks), ("Tanggal", tgl), ("KodeMekanik", teks), ("Total", num)], []),
        "GlbM_Mekanik": ([("Kode", teks), ("Nama", teks)], []),
    }
    return {"db_engine": engine, "tables": {
        c(n): {"columns": [{"name": c(k), "type": t} for k, t in kol],
               "primary_key": [] if campuran else [c(p) for p in pk], "foreign_keys": []}
        for n, (kol, pk) in tabel.items()}}


def _dataset(skema: dict, engine: str) -> list[dict]:
    katalog = katalog_dari_skema(skema["tables"])
    hasil = []
    for i, (kode, tabel) in enumerate([("jual", "UntT_Penjualan"), ("pelanggan", "GlbM_Customer"),
                                       ("wo", "SrvT_WO"), ("mekanik", "GlbM_Mekanik")], start=1):
        nama = tabel if engine == "clickhouse" else tabel.lower()
        filt = [{"kolom": "batal", "operator": "bukan_benar"}] if kode == "jual" else []
        definisi = kd.periksa_dataset({"kode": kode, "nama": kode, "grain": "baris", "sumber_sql_from": nama,
                                       "filter_wajib": filt}, katalog, DIALEK[engine])
        detail = {"kolom": [{"nama": k["nama"], "tabel": k["tabel"], "kolom": k["kolom"]} for k in definisi["_kolom"]],
                  "sql": kd.susun_sql_dataset(definisi, DIALEK[engine])}
        hasil.append({"id": i, "kode": kode, "sql": detail["sql"],
                      "tabel": {k["tabel"] for k in detail["kolom"]}, "kolom": rd.kolom_dataset(detail, skema)})
    return hasil


def _ringkas(usulan):
    return sorted((u["asal"], u["tujuan"], u["pasangan_kolom"][0]["asal"], u["pasangan_kolom"][0]["tujuan"])
                  for u in usulan)


@pytest.mark.parametrize("engine", ["postgresql", "clickhouse"])
def test_usulan_dari_nama_entitas_tanpa_kolom_generik(engine):
    usulan = rd.usulan_pasangan(_dataset(_skema(engine), engine))
    # kode_customer → GlbM_Customer.kode dan kodemekanik → GlbM_Mekanik.kode; `nomor`, `nama`, `userbatal`
    # sama nama di banyak tabel tetapi generik atau kolom audit, jadi tidak diusulkan.
    assert _ringkas(usulan) == [("jual", "pelanggan", "kode_customer", "kode"),
                                ("wo", "mekanik", "kodemekanik", "kode")]
    assert {u["sumber_usulan"] for u in usulan} == {"profil"}


def test_usulan_foreign_key_didahulukan():
    skema = _skema("postgresql")
    skema["tables"]["untt_penjualan"]["foreign_keys"] = [
        {"column": "kode_customer", "references_table": "public.glbm_customer", "references_column": "kode"}]
    usulan = rd.usulan_pasangan(_dataset(skema, "postgresql"))
    assert usulan[0]["sumber_usulan"] == "foreign_key"
    assert _ringkas(usulan[:1]) == [("jual", "pelanggan", "kode_customer", "kode")]
    assert len([u for u in usulan if u["asal"] == "jual"]) == 1


def test_keluarga_tipe():
    assert rd.keluarga_tipe("Nullable(String)") == "teks"
    assert rd.keluarga_tipe("LowCardinality(String)") == "teks"
    assert rd.keluarga_tipe("character varying(20)") == "teks"
    assert rd.keluarga_tipe("nvarchar") == "teks"
    assert rd.keluarga_tipe("integer") == "angka"
    assert rd.keluarga_tipe("Nullable(UInt32)") == "angka"
    assert rd.keluarga_tipe("numeric(18,2)") == "angka"
    assert rd.keluarga_tipe("timestamp without time zone") == "tanggal"
    assert rd.keluarga_tipe("boolean") == "flag"


def test_periksa_pasangan():
    ds = {d["kode"]: d for d in _dataset(_skema("postgresql"), "postgresql")}
    jual, pel = ds["jual"]["kolom"], ds["pelanggan"]["kolom"]
    assert rd.periksa_pasangan([{"asal": "KODE_CUSTOMER", "tujuan": "Kode"}], jual, pel) == [
        {"asal": "kode_customer", "tujuan": "kode"}]
    with pytest.raises(rd.RelasiTidakValid, match="tidak ada di dataset asal"):
        rd.periksa_pasangan([{"asal": "x", "tujuan": "kode"}], jual, pel)
    with pytest.raises(rd.RelasiTidakValid, match="tidak bisa dijadikan kunci"):
        rd.periksa_pasangan([{"asal": "tanggal", "tujuan": "kode"}], jual, pel)
    with pytest.raises(rd.RelasiTidakValid, match="lebih dari sekali"):
        rd.periksa_pasangan([{"asal": "kode_customer", "tujuan": "kode"}] * 2, jual, pel)
    with pytest.raises(rd.RelasiTidakValid, match="1 sampai"):
        rd.periksa_pasangan([], jual, pel)


@pytest.mark.parametrize("engine", sorted(DIALEK))
def test_sql_bukti_lolos_verifier_semua_engine(engine):
    skema = _skema(engine)
    ds = {d["kode"]: d for d in _dataset(skema, engine)}
    d = DIALEK[engine]
    pasangan = [{"asal": "kode_customer", "tujuan": "kode"}]
    sqls = [rd.susun_sql_kunci(ds["jual"]["sql"], ["kode_customer"], d),
            rd.susun_sql_kunci(ds["pelanggan"]["sql"], ["kode"], d),
            rd.susun_sql_cocok(ds["jual"]["sql"], ds["pelanggan"]["sql"], pasangan, d),
            rd.susun_sql_cocok(ds["jual"]["sql"], ds["pelanggan"]["sql"],
                               pasangan + [{"asal": "userbatal", "tujuan": "userbatal"}], d)]
    assert "LEFT" not in sqls[2].upper()
    with source_scope(SourceConfig(db_engine=engine, db_name="db")):
        for sql in sqls:
            v = verify_sql(sql, skema)
            assert v["ok"], (engine, sql, v.get("reason"))


def test_nilai_bukti():
    n = rd.nilai_bukti({"baris": 100, "kunci": 40}, {"baris": 50, "kunci": 50}, 90)
    assert (n["kardinalitas"], n["persen_cocok"], n["alasan"]) == ("n:1", 90.0, None)
    assert rd.nilai_bukti({"baris": 10, "kunci": 10}, {"baris": 50, "kunci": 50}, 10)["kardinalitas"] == "1:1"
    tidak_unik = rd.nilai_bukti({"baris": 10, "kunci": 5}, {"baris": 50, "kunci": 30}, 10)
    assert tidak_unik["kardinalitas"] is None and "tidak unik" in tidak_unik["alasan"]
    assert "Tidak ada nilai" in rd.nilai_bukti({"baris": 10, "kunci": 5}, {"baris": 5, "kunci": 5}, 0)["alasan"]
    assert "tujuan tidak punya" in rd.nilai_bukti({"baris": 1, "kunci": 1}, {"baris": None, "kunci": 0}, 0)["alasan"]


def test_bukti_membaca_hasil_dan_penolakan(monkeypatch):
    skema = _skema("postgresql")
    ds = _dataset(skema, "postgresql")

    async def siapkan(_pool, _db, payload):
        a = next(d for d in ds if d["id"] == payload["dataset_asal_id"])
        t = next(d for d in ds if d["id"] == payload["dataset_tujuan_id"])
        return {"db_engine": "postgresql", "db_name": "db"}, skema, [], a, t, rd.periksa_pasangan(
            payload["pasangan_kolom"], a["kolom"], t["kolom"])

    class Pool:
        async def get_pool(self, _tenant):
            return object()

    monkeypatch.setattr(rd, "_siapkan", siapkan)
    monkeypatch.setattr("app.services.database_source.source_from_tenant",
                        lambda t: SourceConfig(db_engine="postgresql", db_name="db"))

    async def jalankan(pool, sql, schema_config, *, kb_forbidden=None):
        if "AS cocok" in sql:
            return {"verdict": {"ok": True}, "result": {"columns": ["cocok"], "rows": [[95]]}}
        baris = [[40, 100]] if "kode_customer" in sql else [[50, 50]]
        return {"verdict": {"ok": True}, "result": {"columns": ["kunci", "baris"], "rows": baris}}

    payload = {"dataset_asal_id": 1, "dataset_tujuan_id": 2,
               "pasangan_kolom": [{"asal": "kode_customer", "tujuan": "kode"}]}
    b = asyncio.run(rd.bukti(None, 1, payload, pool_manager=Pool(), jalankan=jalankan))
    assert (b["asal"], b["tujuan"], b["kardinalitas"], b["persen_cocok"]) == ("jual", "pelanggan", "n:1", 95.0)

    async def tolak(pool, sql, schema_config, *, kb_forbidden=None):
        return {"verdict": {"ok": False, "gate": "explain", "reason": "terlalu mahal"}, "result": None}

    with pytest.raises(rd.RelasiTidakValid, match="verifier menolak"):
        asyncio.run(rd.bukti(None, 1, payload, pool_manager=Pool(), jalankan=tolak))
