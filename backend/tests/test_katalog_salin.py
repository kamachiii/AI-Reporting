"""Review 4.7: templat katalog lintas sumber. Validasi butir terhadap skema tujuan (tanpa database)."""
import pytest

from app.services import katalog_data as svc
from app.services.katalog_definisi import DefinisiTidakValid

KATALOG_SUMBER = {"untt_penjualan": {"nama": "untt_penjualan", "tipe": "tabel",
                                     "kolom": ["nomor", "tanggal", "hjakhir", "batal", "kode_salesman"]}}
# Tujuan berskema sama kecuali kolom `kode_salesman` tidak ada.
KATALOG_TUJUAN = {"untt_penjualan": {"nama": "UNTT_PENJUALAN", "tipe": "tabel",
                                     "kolom": ["NOMOR", "TANGGAL", "HJAKHIR", "BATAL"]}}


def _dataset(kode, dimensi=None, metrik=None):
    return {"id": 1, "kode": kode, "nama": kode.title(), "deskripsi": "", "aktif": True,
            "sumber_sql_from": "untt_penjualan p", "filter_wajib": [{"kolom": "batal", "operator": "bukan_benar"}],
            "kolom_tanggal": "tanggal", "grain": "satu unit", "dimensi": dimensi or [],
            "metrik": metrik or []}


def _metrik(kode, ekspresi):
    return {"kode": kode, "nama": kode, "sinonim": [], "deskripsi": "", "ekspresi": ekspresi, "aditif": True,
            "satuan": "rupiah", "status": "disahkan", "aktif": True}


@pytest.fixture
def palsu(monkeypatch):
    keadaan = {"dialek": {1: "postgres", 2: "postgres"}, "dataset_tujuan": [], "deskripsi_tujuan": []}

    async def konteks(pool, sid):
        return (KATALOG_SUMBER if sid == 1 else KATALOG_TUJUAN), keadaan["dialek"][sid]

    async def isi(pool, sid):
        return keadaan["dataset_sumber"], keadaan["deskripsi_sumber"]

    async def daftar_dataset(pool, sid):
        return keadaan["dataset_tujuan"]

    async def daftar_deskripsi(pool, sid, tabel=None):
        return keadaan["deskripsi_tujuan"]

    monkeypatch.setattr(svc, "konteks_sumber", konteks)
    monkeypatch.setattr(svc, "_isi_katalog_sumber", isi)
    monkeypatch.setattr(svc, "daftar_dataset", daftar_dataset)
    monkeypatch.setattr(svc, "daftar_deskripsi", daftar_deskripsi)
    keadaan["dataset_sumber"] = [
        _dataset("penjualan", metrik=[_metrik("omzet", "SUM(hjakhir)")]),
        _dataset("per_sales", dimensi=[{"kolom": "kode_salesman", "label": "Sales"}],
                 metrik=[_metrik("omzet_sales", "SUM(hjakhir)")]),
    ]
    keadaan["deskripsi_sumber"] = [
        {"tabel": "untt_penjualan", "kolom": "hjakhir", "deskripsi": "harga jual final"},
        {"tabel": "untt_penjualan", "kolom": "kode_salesman", "deskripsi": "kode sales"},
    ]
    return keadaan


@pytest.mark.anyio
async def test_pratinjau_menandai_siap_tidak_valid_dan_nama_kanonik_tujuan(palsu):
    hasil = await svc.salin_katalog(None, 1, 2, 7)
    assert hasil["diterapkan"] is False
    status = {(b["jenis"], b.get("kode") or b.get("kolom")): b["status"] for b in hasil["butir"]}
    assert status == {("deskripsi", "HJAKHIR"): "siap", ("deskripsi", "kode_salesman"): "tidak_valid",
                      ("dataset", "penjualan"): "siap", ("metrik", "omzet"): "siap",
                      ("dataset", "per_sales"): "tidak_valid", ("metrik", "omzet_sales"): "tidak_valid"}
    assert hasil["ringkasan"] == {"siap": 3, "sudah_ada": 0, "tidak_valid": 3}
    deskripsi = next(b for b in hasil["butir"] if b["jenis"] == "deskripsi" and b["status"] == "siap")
    assert deskripsi["tabel"] == "UNTT_PENJUALAN"
    assert all("definisi" not in b for b in hasil["butir"])
    metrik_yatim = next(b for b in hasil["butir"] if b.get("kode") == "omzet_sales")
    assert "induknya tidak valid" in metrik_yatim["galat"]


@pytest.mark.anyio
async def test_terapkan_ditolak_bila_ada_yang_tidak_valid_tanpa_menyentuh_database(palsu):
    # pool None: penyimpanan apa pun akan gagal, jadi lolosnya galat validasi membuktikan tidak ada tulisan.
    with pytest.raises(DefinisiTidakValid, match="tidak ada yang disalin"):
        await svc.salin_katalog(None, 1, 2, 7, terapkan=True)


@pytest.mark.anyio
async def test_butir_yang_sudah_ada_di_tujuan_dilewati_tidak_ditimpa(palsu):
    palsu["dataset_sumber"] = palsu["dataset_sumber"][:1]
    palsu["deskripsi_sumber"] = palsu["deskripsi_sumber"][:1]
    palsu["dataset_tujuan"] = [{"kode": "penjualan"}]
    palsu["deskripsi_tujuan"] = [{"tabel": "UNTT_PENJUALAN", "kolom": "HJAKHIR"}]
    hasil = await svc.salin_katalog(None, 1, 2, 7)
    assert {b["status"] for b in hasil["butir"]} == {"sudah_ada"}
    # Tidak ada butir `siap`: terapkan tidak menulis apa pun (pool None tidak disentuh untuk insert).
    assert hasil["ringkasan"]["sudah_ada"] == 3


@pytest.mark.anyio
async def test_sumber_sama_atau_dialek_berbeda_ditolak(palsu):
    with pytest.raises(DefinisiTidakValid, match="harus berbeda"):
        await svc.salin_katalog(None, 2, 2, 7)
    palsu["dialek"][1] = "tsql"
    with pytest.raises(DefinisiTidakValid, match="jenis database yang sama"):
        await svc.salin_katalog(None, 1, 2, 7)
