"""Kesiapan per domain (Fase 2.5) dan penjagaan tipe kolom saat skema berubah (Fase 2.6)."""
import asyncio

import pytest

from app.services import kesiapan as ks

pytestmark = pytest.mark.contract


def _ds(**isi):
    dasar = {"id": 1, "kode": "jual", "aktif": True, "galat": None, "perubahan_tipe": [],
             "metrik": [{"status": "disahkan", "aktif": True}],
             "uji_silang": [{"tahun": 2023, "status": "cocok"}]}
    return {**dasar, **isi}


def test_domain_pertanyaan():
    assert ks.domain_pertanyaan({"domains": {"penjualan": {}}}, "berapa penjualan 2023") == ["penjualan_unit"]
    assert ks.domain_pertanyaan({"domains": {"servis": {}, "pembelian": {}}}, "x") == ["servis", "pembelian"]
    # Suku cadang di luar empat domain: tidak ditahan.
    assert ks.domain_pertanyaan({"domains": {"penjualan": {}, "part": {}}}, "penjualan sparepart") == []
    assert ks.domain_pertanyaan({"domains": {}}, "stok unit per gudang") == ["stok"]
    assert ks.domain_pertanyaan({"domains": {"part": {}}}, "stok sparepart") == []
    assert ks.domain_pertanyaan(None, "halo") == []


@pytest.mark.parametrize("pertanyaan,domain", [
    # Uji hidup 8 Des: "unit terjual" tidak dikenali domain_specs, pertanyaan campuran ditolak keliru.
    ("Berapa stok parts dan jumlah unit terjual tahun 2023?", ["penjualan_unit", "stok"]),
    ("stok unit dan pembelian unit 2024", ["pembelian", "stok"]),
    ("stok bahan dan jumlah WO bulan ini", ["servis", "stok"]),
    ("Berapa stok parts saat ini?", ["stok"]),
    # Tanpa stok, pola tambahan tidak dipakai: perilaku lama (dari request_spec saja).
    ("Berapa jumlah unit terjual tahun 2023?", []),
])
def test_domain_pertanyaan_campuran_dengan_stok(pertanyaan, domain):
    assert ks.domain_pertanyaan({"domains": {}}, pertanyaan) == domain


def test_pertanyaan_campuran_tidak_ditolak_bila_ada_domain_siap(monkeypatch):
    async def status(_pool, _sid):
        return {"penjualan_unit": "siap", "pembelian": "siap", "servis": "siap", "stok": "belum"}

    monkeypatch.setattr(ks, "status_sumber", status)
    tenant = {"kesiapan_wajib": True, "db_connection_id": 44}

    def tanya(q):
        return asyncio.run(ks.gerbang_chat(None, tenant, {"domains": {}}, q))

    assert tanya("Berapa stok parts dan jumlah unit terjual tahun 2023?") is None
    assert "stok" in tanya("Berapa stok parts saat ini?")


def test_nilai_domain_siap_sebagian_belum():
    assert ks.nilai_domain([]) == ("belum", ["Belum ada dataset aktif untuk domain ini."])
    assert ks.nilai_domain([_ds(aktif=False)])[0] == "belum"
    assert ks.nilai_domain([_ds()]) == ("siap", [])
    assert ks.nilai_domain([_ds(uji_silang=[{"tahun": 2023, "status": "dijelaskan"}])]) == ("siap", [])
    status, alasan = ks.nilai_domain([_ds(uji_silang=[{"tahun": 2023, "status": "belum_diisi"}])])
    assert status == "sebagian" and "belum diuji silang" in alasan[0]
    status, alasan = ks.nilai_domain([_ds(uji_silang=[{"tahun": 2022, "status": "selisih"},
                                                      {"tahun": 2023, "status": "cocok"}])])
    assert status == "sebagian" and "2022 selisih" in alasan[0]
    status, alasan = ks.nilai_domain([_ds(metrik=[{"status": "draf", "aktif": True}])])
    assert status == "sebagian" and "metrik disahkan" in alasan[0]
    status, alasan = ks.nilai_domain([_ds(galat="Kolom 'batal' tidak ada")])
    assert status == "sebagian" and alasan == ["Definisi jual tidak valid terhadap skema saat ini: Kolom 'batal' tidak ada"]
    status, alasan = ks.nilai_domain([_ds(perubahan_tipe=["T.hjakhir: numeric -> text"])])
    assert status == "sebagian" and "Tipe kolom jual berubah" in alasan[0]


def _detail(skema_tipe="numeric"):
    data = {"kolom_tanggal": "tanggal", "filter_wajib": [{"kolom": "batal", "operator": "bukan_benar"}],
            "metrik": [{"ekspresi": "SUM(hjakhir)", "aktif": True}, {"ekspresi": "SUM(diskon)", "aktif": False}],
            "kolom": [{"nama": n, "tabel": "UntT_Penjualan", "kolom": f} for n, f in
                      (("tanggal", "Tanggal"), ("batal", "Batal"), ("hjakhir", "HJAkhir"), ("diskon", "Diskon"),
                       ("nomor", "Nomor"))]}
    skema = {"tables": {"UntT_Penjualan": {"columns": [
        {"name": "Tanggal", "type": "DateTime"}, {"name": "Batal", "type": "Bool"},
        {"name": "HJAkhir", "type": skema_tipe}, {"name": "Diskon", "type": "numeric"},
        {"name": "Nomor", "type": "String"}]}}}
    return data, skema


def test_sidik_tipe_hanya_kolom_yang_dipakai():
    data, skema = _detail()
    assert ks.kolom_dipakai(data, "clickhouse") == {"tanggal", "batal", "hjakhir"}
    assert ks.sidik_tipe(data, skema, "clickhouse") == {
        "UntT_Penjualan.Batal": "Bool", "UntT_Penjualan.HJAkhir": "numeric", "UntT_Penjualan.Tanggal": "DateTime"}


def test_perubahan_tipe_terdeteksi_setelah_refresh_skema():
    data, skema = _detail()
    lama = ks.sidik_tipe(data, skema, "clickhouse")
    _d, skema_baru = _detail("String")
    baru = ks.sidik_tipe(data, skema_baru, "clickhouse")
    assert ks.perubahan_tipe(lama, baru) == ["UntT_Penjualan.HJAkhir: numeric -> String"]
    assert ks.perubahan_tipe(None, baru) == []
    assert ks.perubahan_tipe(lama, {}) == []  # kolom hilang ditangani validasi definisi


def test_pesan_belum():
    assert ks.pesan_belum(["servis"]) == "Data servis belum dikonfigurasi admin, jadi pertanyaan ini belum bisa dijawab."
    assert "penjualan unit dan stok" in ks.pesan_belum(["penjualan_unit", "stok"])


def test_gerbang_chat(monkeypatch):
    status = {"penjualan_unit": "siap", "pembelian": "sebagian", "servis": "belum", "stok": "belum"}

    async def status_sumber(_pool, _db):
        return status

    monkeypatch.setattr(ks, "status_sumber", status_sumber)
    tenant = {"kesiapan_wajib": True, "db_connection_id": 44}

    def gerbang(t, domains, q="x"):
        return asyncio.run(ks.gerbang_chat(None, t, {"domains": {d: {} for d in domains}}, q))

    assert gerbang(tenant, ["servis"]) == ks.pesan_belum(["servis"])
    assert gerbang(tenant, ["penjualan"]) is None
    assert gerbang(tenant, ["pembelian"]) is None  # Sebagian tetap dijawab
    assert gerbang(tenant, ["penjualan", "servis"]) is None  # sebagian domain siap: diteruskan
    assert gerbang(tenant, []) is None
    assert gerbang({**tenant, "kesiapan_wajib": False}, ["servis"]) is None

    async def gagal(_pool, _db):
        raise ks.pd.ProfilTidakTersedia("snapshot belum ada")

    monkeypatch.setattr(ks, "status_sumber", gagal)
    assert gerbang(tenant, ["servis"]) is None  # gagal hitung: tidak menahan chat


def test_jawab_belum_siap_menyimpan_dan_mengaudit(monkeypatch):
    import app.services.chat_pipeline as cp
    tercatat = []

    async def conv(pool, user_id, branch, q, conversation_id=None):
        return 77

    async def pesan(pool, cid, role, isi):
        tercatat.append((cid, role))

    async def audit(pool, **kw):
        tercatat.append(("audit", kw["ai_json_filter"]["mode"], kw["status"]))
        return 9

    monkeypatch.setattr(cp, "ambil_atau_buat_conversation", conv)
    monkeypatch.setattr(cp, "simpan_pesan", pesan)
    monkeypatch.setattr(cp, "tulis_audit", audit)
    r = asyncio.run(ks.jawab_belum_siap(None, {"user_id": 1}, "B1", None, "jumlah WO", "Data servis belum.", 0.0))
    assert (r["ringkasan"], r["conversation_id"], r["query_id"], r["result_quality"]) == (
        "Data servis belum.", 77, 9, "domain_belum_siap")
    assert tercatat == [(77, "user"), ("audit", "kesiapan_domain", "rejected"), (77, "assistant")]


class _PoolKesiapan:
    """Core pool tiruan: satu dataset domain penjualan, satu metrik disahkan."""

    def __init__(self):
        self.update = []

    async def fetch(self, sql, *args):
        if "FROM dataset WHERE db_connection_id" in sql:
            return [{"id": 7, "domain": "penjualan_unit", "sidik_tipe": None}]
        return [{"id": 1, "dataset_id": 7, "kode": "omzet", "ekspresi": "SUM(hjakhir)", "aditif": True,
                 "status": "disahkan", "aktif": True}]

    async def execute(self, sql, *args):
        self.update.append(sql)


@pytest.mark.parametrize("kolom,status", [
    (["nomor", "tanggal", "hjakhir", "batal", "retur"], "siap"),
    (["nomor", "tanggal", "hjakhir", "retur"], "sebagian"),
])
def test_kolom_dihapus_dari_skema_menurunkan_domain_ke_sebagian(monkeypatch, kolom, status):
    """Uji akhir Fase 2 butir 5: refresh skema tanpa kolom filter -> definisi tidak valid -> Sebagian."""
    from app.services import katalog_data, uji_silang

    async def dataset(_pool, _id):
        return {"id": 7, "db_connection_id": 44, "kode": "penjualan_unit_valid", "nama": "Penjualan unit valid",
                "grain": "satu unit terjual", "sumber_sql_from": "untt_penjualan p", "kolom_tanggal": "tanggal",
                "filter_wajib": [{"kolom": "batal", "operator": "bukan_benar"}], "dimensi": [], "aktif": True}

    async def konteks(_pool, _sid):
        return {"untt_penjualan": {"nama": "untt_penjualan", "tipe": "tabel", "kolom": kolom}}, "postgres"

    async def uji(_pool, _id):
        return {"items": [{"tahun": 2023, "status": "cocok"}]}

    monkeypatch.setattr(katalog_data, "_ambil_dataset", dataset)
    monkeypatch.setattr(katalog_data, "konteks_sumber", konteks)
    monkeypatch.setattr(uji_silang, "daftar", uji)
    skema = {"tables": {"untt_penjualan": {"columns": [{"name": k, "type": "text"} for k in kolom]}}}
    hasil = asyncio.run(ks._dataset_domain(_PoolKesiapan(), 44, skema, "postgres"))
    nilai, alasan = ks.nilai_domain(hasil)
    assert nilai == status
    if status == "sebagian":
        assert "tidak valid terhadap skema saat ini" in alasan[0] and "batal" in alasan[0]
