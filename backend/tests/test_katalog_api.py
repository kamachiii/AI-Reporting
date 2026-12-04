"""Router admin katalog data: akses admin platform, pemetaan galat, payload, dan audit."""
import pytest
from fastapi.testclient import TestClient

from app.core.security import require_platform_admin
from app.main import app
from app.routers.admin import katalog as router_katalog
from app.services import katalog_data as svc
from app.services.katalog_definisi import DefinisiTidakValid


@pytest.fixture
def klien(monkeypatch):
    pool = object()
    audit = []

    async def _pool():
        return pool

    async def _audit(pool_, user, aksi, target, status="success", detail=None):
        audit.append((aksi, target, status))

    monkeypatch.setattr(router_katalog, "get_core_pool", _pool)
    monkeypatch.setattr(router_katalog, "_audit", _audit)
    app.dependency_overrides[require_platform_admin] = lambda: {
        "user_id": 7, "role": "admin", "is_root_admin": True, "is_platform_admin": True, "companies": []}
    yield TestClient(app), audit, monkeypatch
    app.dependency_overrides.clear()


DATASET = {"kode": "penjualan_unit_valid", "nama": "Penjualan unit valid", "grain": "satu unit terjual",
           "sumber_sql_from": "untt_penjualan p",
           "filter_wajib": [{"kolom": "batal", "operator": "bukan_benar"}],
           "kolom_tanggal": "tanggal", "dimensi": [{"kolom": "kode_salesman", "label": "Salesman"}]}


def test_katalog_tolak_tanpa_token():
    app.dependency_overrides.clear()
    client = TestClient(app)
    for metode, url in (("get", "/admin/katalog/sumber/1/dataset"),
                        ("post", "/admin/katalog/metrik/1/sahkan"),
                        ("put", "/admin/katalog/sumber/1/deskripsi")):
        assert getattr(client, metode)(url).status_code in (401, 403)


def test_buat_dataset_meneruskan_payload_dan_mengaudit(klien):
    client, audit, mp = klien
    diterima = {}

    async def buat(pool, sid, payload, user_id):
        diterima.update(sid=sid, payload=payload, user_id=user_id)
        return {"id": 3, "kode": payload["kode"], "versi": 1}

    mp.setattr(svc, "buat_dataset", buat)
    resp = client.post("/admin/katalog/sumber/17/dataset", json=DATASET)
    assert resp.status_code == 201
    assert diterima["sid"] == 17 and diterima["user_id"] == 7
    assert diterima["payload"]["filter_wajib"] == [{"kolom": "batal", "operator": "bukan_benar", "nilai": None}]
    assert audit == [("katalog-dataset-create", "penjualan_unit_valid v1", "success")]


@pytest.mark.parametrize("galat, kode", [
    (DefinisiTidakValid("kolom hantu"), 400),
    (svc.KatalogTidakAda("tidak ada"), 404),
    (svc.KatalogBentrok("sudah dipakai"), 409),
])
def test_galat_layanan_dipetakan_dan_diaudit(klien, galat, kode):
    client, audit, mp = klien

    async def gagal(*a, **k):
        raise galat

    mp.setattr(svc, "buat_dataset", gagal)
    resp = client.post("/admin/katalog/sumber/17/dataset", json=DATASET)
    assert resp.status_code == kode
    assert resp.json()["detail"] == str(galat)
    assert audit[-1][2] == "error"


def test_operator_filter_tidak_dikenal_ditolak_skema(klien):
    client, _, _ = klien
    salah = {**DATASET, "filter_wajib": [{"kolom": "batal", "operator": "LIKE"}]}
    assert client.post("/admin/katalog/sumber/17/dataset", json=salah).status_code == 422


def test_metrik_wajib_aditif_dan_satuan_resmi(klien):
    client, _, _ = klien
    dasar = {"kode": "omzet", "nama": "Omzet", "ekspresi": "SUM(hjakhir)", "satuan": "rupiah"}
    assert client.post("/admin/katalog/dataset/3/metrik", json=dasar).status_code == 422
    assert client.post("/admin/katalog/dataset/3/metrik",
                       json={**dasar, "aditif": True, "satuan": "dolar"}).status_code == 422


def test_ubah_dataset_hapus_kolom_tanggal_dikirim_sebagai_kosong(klien):
    client, audit, mp = klien
    diterima = {}

    async def ubah(pool, dataset_id, payload, user_id):
        diterima.update(payload)
        return {"kode": "x", "versi": 2, "metrik_kembali_draf": 1}

    mp.setattr(svc, "ubah_dataset", ubah)
    resp = client.put("/admin/katalog/dataset/3", json={"hapus_kolom_tanggal": True})
    assert resp.status_code == 200
    assert diterima["kolom_tanggal"] == "" and "hapus_kolom_tanggal" not in diterima
    assert "metrik_kembali_draf=1" in audit[-1][1]


def test_sahkan_metrik_mencatat_versi(klien):
    client, audit, mp = klien

    async def sahkan(pool, metrik_id, user_id):
        assert (metrik_id, user_id) == (9, 7)
        return {"kode": "omzet", "versi": 4, "status": "disahkan"}

    mp.setattr(svc, "sahkan_metrik", sahkan)
    resp = client.post("/admin/katalog/metrik/9/sahkan")
    assert resp.status_code == 200 and resp.json()["status"] == "disahkan"
    assert audit[-1] == ("katalog-metrik-sahkan", "omzet v4", "success")


def test_riwayat_hanya_dataset_atau_metrik(klien):
    client, _, mp = klien

    async def riwayat(pool, entitas, entitas_id):
        return [{"versi": 1}]

    mp.setattr(svc, "riwayat", riwayat)
    assert client.get("/admin/katalog/metrik/2/riwayat").json() == {"items": [{"versi": 1}]}
    assert client.get("/admin/katalog/users/2/riwayat").status_code == 422


def test_salin_pratinjau_tanpa_audit_dan_terapkan_diaudit(klien):
    client, audit, mp = klien
    panggilan = []

    async def salin(pool, sumber_id, tujuan_id, user_id, terapkan=False):
        panggilan.append((sumber_id, tujuan_id, user_id, terapkan))
        return {"diterapkan": terapkan, "ringkasan": {"siap": 3, "sudah_ada": 1, "tidak_valid": 0}, "butir": []}

    mp.setattr(svc, "salin_katalog", salin)
    assert client.post("/admin/katalog/sumber/9/salin", json={"sumber_id": 4}).status_code == 200
    assert audit == []
    resp = client.post("/admin/katalog/sumber/9/salin", json={"sumber_id": 4, "terapkan": True})
    assert resp.status_code == 200 and resp.json()["diterapkan"] is True
    assert panggilan == [(4, 9, 7, False), (4, 9, 7, True)]
    assert audit == [("katalog-salin", "sumber=4 ke 9 disalin=3 dilewati=1", "success")]


def test_salin_galat_validasi_400_dan_diaudit_saat_terapkan(klien):
    client, audit, mp = klien

    async def salin(pool, sumber_id, tujuan_id, user_id, terapkan=False):
        raise DefinisiTidakValid("Ada definisi yang tidak valid")

    mp.setattr(svc, "salin_katalog", salin)
    resp = client.post("/admin/katalog/sumber/9/salin", json={"sumber_id": 4, "terapkan": True})
    assert resp.status_code == 400 and "tidak valid" in resp.json()["detail"]
    assert audit == [("katalog-salin", "sumber=4 ke 9", "error")]
    assert client.post("/admin/katalog/sumber/9/salin", json={"sumber_id": 0}).status_code == 422
