"""Admin sistem: katalog data (deskripsi objek, dataset, metrik) per sumber (migrasi 043).

Hanya admin platform. Admin mendefinisikan, aplikasi menerapkan (fase 4), model memilih.
Definisi divalidasi terhadap katalog skema sumber; SQL hasilnya tetap lewat verifier saat dijalankan.
"""
import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.database import get_core_pool
from app.core.security import require_platform_admin
from app.services import katalog_data as svc
from app.services import kesiapan
from app.services import profil_data
from app.services import relasi_dataset as relasi
from app.services import uji_silang
from app.services import usulan_definisi as usulan
from app.services.katalog_definisi import DefinisiTidakValid
from app.services.admin_audit import catat_admin

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/katalog", tags=["Admin - Katalog Data"])

_GALAT = (svc.KatalogTidakAda, svc.KatalogBentrok, DefinisiTidakValid)


def _http(e: Exception) -> HTTPException:
    if isinstance(e, svc.KatalogTidakAda):
        return HTTPException(status_code=404, detail=str(e))
    if isinstance(e, svc.KatalogBentrok):
        return HTTPException(status_code=409, detail=str(e))
    return HTTPException(status_code=400, detail=str(e))


# Satu helper audit admin untuk semua router (review 2.5).
_audit = catat_admin


class FilterWajib(BaseModel):
    kolom: str = Field(min_length=1, max_length=200)
    operator: Literal["=", "<>", "in", "not_in", "is_null", "is_not_null", "bukan_benar"]
    nilai: Any = None


class Dimensi(BaseModel):
    kolom: str = Field(min_length=1, max_length=200)
    label: str = Field(default="", max_length=120)


class DatasetBuat(BaseModel):
    kode: str = Field(min_length=2, max_length=60)
    nama: str = Field(min_length=1, max_length=160)
    deskripsi: str = Field(default="", max_length=2000)
    sumber_sql_from: str = Field(min_length=1, max_length=4000)
    filter_wajib: list[FilterWajib] = Field(default_factory=list, max_length=20)
    kolom_tanggal: str | None = Field(default=None, max_length=200)
    grain: str = Field(min_length=1, max_length=300)
    dimensi: list[Dimensi] = Field(default_factory=list, max_length=40)
    domain: Literal["penjualan_unit", "pembelian", "servis", "stok"] | None = None


class DatasetUbah(BaseModel):
    nama: str | None = Field(default=None, max_length=160)
    deskripsi: str | None = Field(default=None, max_length=2000)
    sumber_sql_from: str | None = Field(default=None, max_length=4000)
    filter_wajib: list[FilterWajib] | None = Field(default=None, max_length=20)
    kolom_tanggal: str | None = Field(default=None, max_length=200)
    hapus_kolom_tanggal: bool = False
    grain: str | None = Field(default=None, max_length=300)
    dimensi: list[Dimensi] | None = Field(default=None, max_length=40)
    aktif: bool | None = None
    # "" melepas domain kesiapan; None tidak mengubah.
    domain: Literal["penjualan_unit", "pembelian", "servis", "stok", ""] | None = None


class MetrikBuat(BaseModel):
    kode: str = Field(min_length=2, max_length=60)
    nama: str = Field(min_length=1, max_length=160)
    sinonim: list[str] = Field(default_factory=list, max_length=20)
    deskripsi: str = Field(default="", max_length=2000)
    ekspresi: str = Field(min_length=1, max_length=2000)
    aditif: bool
    satuan: Literal["rupiah", "unit", "dokumen", "persen", "hari", "lainnya"]


class MetrikUbah(BaseModel):
    nama: str | None = Field(default=None, max_length=160)
    sinonim: list[str] | None = Field(default=None, max_length=20)
    deskripsi: str | None = Field(default=None, max_length=2000)
    ekspresi: str | None = Field(default=None, max_length=2000)
    aditif: bool | None = None
    satuan: Literal["rupiah", "unit", "dokumen", "persen", "hari", "lainnya"] | None = None
    aktif: bool | None = None


class DeskripsiSimpan(BaseModel):
    tabel: str = Field(min_length=1, max_length=160)
    kolom: str | None = Field(default=None, max_length=160)
    deskripsi: str = Field(min_length=1, max_length=1000)


class DeskripsiHapus(BaseModel):
    tabel: str = Field(min_length=1, max_length=160)
    kolom: str | None = Field(default=None, max_length=160)


def _dump_dataset(payload: BaseModel) -> dict:
    data = payload.model_dump()
    for kunci in ("filter_wajib", "dimensi"):
        if data.get(kunci) is not None:
            data[kunci] = [dict(x) for x in data[kunci]]
    return data


# ---------------------------------------------------------------- dataset

@router.get("/sumber/{db_connection_id}/dataset")
async def daftar_dataset(db_connection_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    return {"items": await svc.daftar_dataset(pool, db_connection_id)}


@router.post("/sumber/{db_connection_id}/dataset/periksa")
async def periksa_dataset(db_connection_id: int, payload: DatasetBuat,
                          user=Depends(require_platform_admin)):
    """Validasi tanpa menyimpan; mengembalikan kolom dataset dan SQL tersusun."""
    pool = await get_core_pool()
    try:
        return await svc.periksa_dataset(pool, db_connection_id, _dump_dataset(payload))
    except _GALAT as e:
        raise _http(e)


@router.post("/sumber/{db_connection_id}/dataset", status_code=201)
async def buat_dataset(db_connection_id: int, payload: DatasetBuat,
                       user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        hasil = await svc.buat_dataset(pool, db_connection_id, _dump_dataset(payload),
                                       user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "katalog-dataset-create", payload.kode, "error", str(e))
        raise _http(e)
    await _audit(pool, user, "katalog-dataset-create", f"{hasil['kode']} v{hasil['versi']}")
    return hasil


@router.get("/dataset/{dataset_id}")
async def detail_dataset(dataset_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        return await svc.detail_dataset(pool, dataset_id)
    except _GALAT as e:
        raise _http(e)


@router.put("/dataset/{dataset_id}")
async def ubah_dataset(dataset_id: int, payload: DatasetUbah,
                       user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    data = _dump_dataset(payload)
    if data.pop("hapus_kolom_tanggal"):
        data["kolom_tanggal"] = ""
    try:
        hasil = await svc.ubah_dataset(pool, dataset_id, data, user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "katalog-dataset-update", str(dataset_id), "error", str(e))
        raise _http(e)
    await _audit(pool, user, "katalog-dataset-update",
                 f"{hasil['kode']} v{hasil['versi']} metrik_kembali_draf={hasil['metrik_kembali_draf']}")
    return hasil


@router.delete("/dataset/{dataset_id}")
async def hapus_dataset(dataset_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        await svc.hapus_dataset(pool, dataset_id)
    except _GALAT as e:
        await _audit(pool, user, "katalog-dataset-delete", str(dataset_id), "error", str(e))
        raise _http(e)
    await _audit(pool, user, "katalog-dataset-delete", str(dataset_id))
    return {"deleted": dataset_id}


# ---------------------------------------------------------------- metrik

@router.post("/dataset/{dataset_id}/metrik", status_code=201)
async def buat_metrik(dataset_id: int, payload: MetrikBuat,
                      user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        hasil = await svc.buat_metrik(pool, dataset_id, payload.model_dump(), user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "katalog-metrik-create", payload.kode, "error", str(e))
        raise _http(e)
    await _audit(pool, user, "katalog-metrik-create", f"{hasil['kode']} v{hasil['versi']}")
    return hasil


@router.get("/metrik/{metrik_id}")
async def detail_metrik(metrik_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        return await svc.detail_metrik(pool, metrik_id)
    except _GALAT as e:
        raise _http(e)


@router.put("/metrik/{metrik_id}")
async def ubah_metrik(metrik_id: int, payload: MetrikUbah,
                      user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        hasil = await svc.ubah_metrik(pool, metrik_id, payload.model_dump(), user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "katalog-metrik-update", str(metrik_id), "error", str(e))
        raise _http(e)
    await _audit(pool, user, "katalog-metrik-update",
                 f"{hasil['kode']} v{hasil['versi']} kembali_draf={hasil['kembali_draf']}")
    return hasil


@router.post("/metrik/{metrik_id}/sahkan")
async def sahkan_metrik(metrik_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        hasil = await svc.sahkan_metrik(pool, metrik_id, user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "katalog-metrik-sahkan", str(metrik_id), "error", str(e))
        raise _http(e)
    await _audit(pool, user, "katalog-metrik-sahkan", f"{hasil['kode']} v{hasil['versi']}")
    return hasil


@router.post("/metrik/{metrik_id}/cabut")
async def cabut_pengesahan(metrik_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        hasil = await svc.cabut_pengesahan(pool, metrik_id, user.get("user_id"))
    except _GALAT as e:
        raise _http(e)
    await _audit(pool, user, "katalog-metrik-cabut", f"{hasil['kode']} v{hasil['versi']}")
    return hasil


@router.delete("/metrik/{metrik_id}")
async def hapus_metrik(metrik_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        await svc.hapus_metrik(pool, metrik_id)
    except _GALAT as e:
        raise _http(e)
    await _audit(pool, user, "katalog-metrik-delete", str(metrik_id))
    return {"deleted": metrik_id}


@router.get("/{entitas}/{entitas_id}/riwayat")
async def riwayat(entitas: Literal["dataset", "metrik"], entitas_id: int,
                  user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    return {"items": await svc.riwayat(pool, entitas, entitas_id)}


# ---------------------------------------------------------------- deskripsi objek

@router.get("/sumber/{db_connection_id}/tabel")
async def objek_tabel(db_connection_id: int, nama: str = Query(..., min_length=1, max_length=160),
                      user=Depends(require_platform_admin)):
    """Kolom satu tabel/view beserta deskripsinya (untuk formulir admin)."""
    pool = await get_core_pool()
    try:
        return await svc.objek_tabel(pool, db_connection_id, nama)
    except _GALAT as e:
        raise _http(e)


@router.get("/sumber/{db_connection_id}/deskripsi")
async def daftar_deskripsi(db_connection_id: int, tabel: str | None = None,
                           user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    return {"items": await svc.daftar_deskripsi(pool, db_connection_id, tabel)}


@router.put("/sumber/{db_connection_id}/deskripsi")
async def simpan_deskripsi(db_connection_id: int, payload: DeskripsiSimpan,
                           user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    target = f"sumber={db_connection_id} {payload.tabel}.{payload.kolom or '*'}"
    try:
        hasil = await svc.simpan_deskripsi(pool, db_connection_id, payload.tabel, payload.kolom,
                                           payload.deskripsi, user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "katalog-deskripsi-simpan", target, "error", str(e))
        raise _http(e)
    await _audit(pool, user, "katalog-deskripsi-simpan", target)
    return hasil


@router.delete("/sumber/{db_connection_id}/deskripsi")
async def hapus_deskripsi(db_connection_id: int, payload: DeskripsiHapus,
                          user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    jumlah = await svc.hapus_deskripsi(pool, db_connection_id, payload.tabel, payload.kolom)
    await _audit(pool, user, "katalog-deskripsi-hapus",
                 f"sumber={db_connection_id} {payload.tabel}.{payload.kolom or '*'} n={jumlah}")
    return {"dihapus": jumlah}


# ---------------------------------------------------------------- salin lintas sumber (review 4.7)

class SalinKatalog(BaseModel):
    sumber_id: int = Field(gt=0)
    terapkan: bool = False


@router.post("/sumber/{db_connection_id}/salin")
async def salin_katalog(db_connection_id: int, payload: SalinKatalog,
                        user=Depends(require_platform_admin)):
    """Templat katalog: salin deskripsi, dataset, dan metrik dari sumber lain ke sumber ini.

    Tanpa `terapkan` hanya pratinjau validasi terhadap skema sumber ini. Butir yang sudah ada tidak ditimpa;
    metrik masuk sebagai draf.
    """
    pool = await get_core_pool()
    target = f"sumber={payload.sumber_id} ke {db_connection_id}"
    try:
        hasil = await svc.salin_katalog(pool, payload.sumber_id, db_connection_id, user.get("user_id"),
                                        terapkan=payload.terapkan)
    except _GALAT as e:
        if payload.terapkan:
            await _audit(pool, user, "katalog-salin", target, "error", str(e))
        raise _http(e)
    if payload.terapkan:
        r = hasil["ringkasan"]
        await _audit(pool, user, "katalog-salin", f"{target} disalin={r['siap']} dilewati={r['sudah_ada']}")
    return hasil


# ---------------------------------------------------------------- profil data (Fase 2.1)

class ProfilJalankan(BaseModel):
    tabel: list[str] = Field(min_length=1, max_length=profil_data.MAKS_TABEL_PER_PANGGILAN)


def _http_profil(e: Exception) -> HTTPException:
    if isinstance(e, profil_data.ProfilTidakTersedia):
        return HTTPException(status_code=409, detail=str(e))
    return HTTPException(status_code=400, detail=str(e))


@router.get("/sumber/{db_connection_id}/profil/kandidat")
async def kandidat_profil(db_connection_id: int, user=Depends(require_platform_admin)):
    """Tabel ber-kolom tanggal dan nominal/flag dari snapshot skema; tidak menyentuh database tenant."""
    pool = await get_core_pool()
    try:
        return {"items": await profil_data.kandidat_sumber(pool, db_connection_id)}
    except (profil_data.ProfilTidakTersedia, ValueError) as e:
        raise _http_profil(e)


@router.get("/sumber/{db_connection_id}/profil")
async def daftar_profil(db_connection_id: int, tabel: str | None = Query(default=None, max_length=255),
                        user=Depends(require_platform_admin)):
    """Profil tersimpan; `basi` menandai tabel yang kolomnya sudah berubah sejak diprofil."""
    pool = await get_core_pool()
    try:
        return {"items": await profil_data.daftar_profil(pool, db_connection_id, tabel)}
    except (profil_data.ProfilTidakTersedia, ValueError) as e:
        raise _http_profil(e)


@router.post("/sumber/{db_connection_id}/profil")
async def jalankan_profil(db_connection_id: int, payload: ProfilJalankan,
                          user=Depends(require_platform_admin)):
    """Jalankan profil baca-saja untuk tabel terpilih. Setiap SQL lewat verifier keamanan; penolakan dicatat."""
    pool = await get_core_pool()
    target = f"sumber={db_connection_id} tabel={','.join(payload.tabel)}"[:300]
    try:
        hasil = await profil_data.jalankan_profil(pool, db_connection_id, payload.tabel, user.get("user_id"))
    except (profil_data.ProfilTidakTersedia, ValueError) as e:
        await _audit(pool, user, "katalog-profil", target, "error", str(e))
        raise _http_profil(e)
    await _audit(pool, user, "katalog-profil", target)
    return hasil


# ---------------------------------------------------------------- usulan definisi (Fase 2.2)

class FilterUsulan(BaseModel):
    kolom: str = Field(min_length=1, max_length=255)
    operator: Literal["bukan_benar", "="] = "bukan_benar"
    nilai: bool | None = None


class PilihanUsulan(BaseModel):
    tabel: str = Field(min_length=1, max_length=255)
    kolom_tanggal: str = Field(min_length=1, max_length=255)
    kolom_nominal: str | None = Field(default=None, max_length=255)
    filter_wajib: list[FilterUsulan] = Field(default_factory=list, max_length=10)


@router.get("/sumber/{db_connection_id}/usulan")
async def usulan_definisi(db_connection_id: int, user=Depends(require_platform_admin)):
    """Usulan dataset per domain dari snapshot skema dan profil tersimpan; tidak menyentuh database tenant."""
    pool = await get_core_pool()
    try:
        return {"items": await usulan.usulan_sumber(pool, db_connection_id)}
    except (profil_data.ProfilTidakTersedia, ValueError) as e:
        raise _http_profil(e)


@router.post("/sumber/{db_connection_id}/usulan/dampak")
async def dampak_usulan(db_connection_id: int, payload: PilihanUsulan, user=Depends(require_platform_admin)):
    """Angka per tahun dengan/tanpa filter dan baris contoh untuk satu pilihan definisi (baca-saja, lewat verifier)."""
    pool = await get_core_pool()
    try:
        return await usulan.dampak_sumber(pool, db_connection_id, payload.model_dump())
    except (profil_data.ProfilTidakTersedia, ValueError) as e:
        raise _http_profil(e)


# ---------------------------------------------------------------- konfirmasi dan uji silang (Fase 2.3)

def _http_definisi(e: Exception) -> HTTPException:
    """Galat katalog lebih dulu (404/409/400), lalu galat profil/usulan."""
    return _http(e) if isinstance(e, _GALAT) else _http_profil(e)


_GALAT_DEFINISI = _GALAT + (profil_data.ProfilTidakTersedia, ValueError)


class KonfirmasiUsulan(PilihanUsulan):
    domain: Literal["penjualan_unit", "pembelian", "servis", "stok"]
    kode: str | None = Field(default=None, min_length=2, max_length=60)
    nama: str | None = Field(default=None, min_length=1, max_length=160)


class UjiSilangSimpan(BaseModel):
    tahun: int = Field(ge=1900, le=2200)
    jumlah_pembanding: int | None = Field(default=None, ge=0)
    nominal_pembanding: float | None = None
    sumber_pembanding: str = Field(min_length=1, max_length=300)
    penjelasan: str | None = Field(default=None, max_length=2000)
    metrik_kode: str | None = Field(default=None, max_length=60)


@router.post("/sumber/{db_connection_id}/usulan/konfirmasi", status_code=201)
async def konfirmasi_usulan(db_connection_id: int, payload: KonfirmasiUsulan,
                            user=Depends(require_platform_admin)):
    """Simpan pilihan admin sebagai dataset beserta metrik dasar berstatus draf."""
    pool = await get_core_pool()
    target = f"sumber={db_connection_id} domain={payload.domain} tabel={payload.tabel}"
    try:
        hasil = await usulan.konfirmasi_usulan(pool, db_connection_id, payload.model_dump(), user.get("user_id"))
    except _GALAT_DEFINISI as e:
        await _audit(pool, user, "katalog-usulan-konfirmasi", target, "error", str(e))
        raise _http_definisi(e)
    await _audit(pool, user, "katalog-usulan-konfirmasi", f"{target} dataset={hasil['kode']}")
    return hasil


@router.get("/dataset/{dataset_id}/uji-silang")
async def daftar_uji_silang(dataset_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        return await uji_silang.daftar(pool, dataset_id)
    except _GALAT_DEFINISI as e:
        raise _http_definisi(e)


@router.post("/dataset/{dataset_id}/uji-silang")
async def simpan_uji_silang(dataset_id: int, payload: UjiSilangSimpan, user=Depends(require_platform_admin)):
    """Hitung angka dataset untuk tahun itu (baca-saja, lewat verifier) dan simpan bersama angka laporan resmi."""
    pool = await get_core_pool()
    target = f"dataset={dataset_id} tahun={payload.tahun}"
    try:
        hasil = await uji_silang.simpan(pool, dataset_id, payload.model_dump(), user.get("user_id"))
    except _GALAT_DEFINISI as e:
        await _audit(pool, user, "katalog-uji-silang", target, "error", str(e))
        raise _http_definisi(e)
    await _audit(pool, user, "katalog-uji-silang", target)
    return hasil


@router.delete("/dataset/{dataset_id}/uji-silang/{tahun}")
async def hapus_uji_silang(dataset_id: int, tahun: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        await uji_silang.hapus(pool, dataset_id, tahun)
    except _GALAT_DEFINISI as e:
        raise _http_definisi(e)
    await _audit(pool, user, "katalog-uji-silang-hapus", f"dataset={dataset_id} tahun={tahun}")
    return {"ok": True}


# ---------------------------------------------------------------- relasi antar dataset (Fase 2.4)

class PasanganKolom(BaseModel):
    asal: str = Field(min_length=1, max_length=200)
    tujuan: str = Field(min_length=1, max_length=200)


class RelasiPilihan(BaseModel):
    dataset_asal_id: int
    dataset_tujuan_id: int
    pasangan_kolom: list[PasanganKolom] = Field(min_length=1, max_length=relasi.MAKS_PASANGAN)
    sumber_usulan: Literal["foreign_key", "profil", "manual"] = "manual"


class RelasiStatus(BaseModel):
    status: Literal["usulan", "disahkan", "ditolak"]


@router.get("/sumber/{db_connection_id}/relasi")
async def daftar_relasi(db_connection_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        return await relasi.daftar(pool, db_connection_id)
    except _GALAT_DEFINISI as e:
        raise _http_definisi(e)


@router.get("/sumber/{db_connection_id}/relasi/usulan")
async def usulan_relasi(db_connection_id: int, user=Depends(require_platform_admin)):
    """Usulan relasi dari foreign key dan nama kolom kunci; tidak menyentuh database tenant."""
    pool = await get_core_pool()
    try:
        return await relasi.usulan_sumber(pool, db_connection_id)
    except _GALAT_DEFINISI as e:
        raise _http_definisi(e)


@router.post("/sumber/{db_connection_id}/relasi/bukti")
async def bukti_relasi(db_connection_id: int, payload: RelasiPilihan, user=Depends(require_platform_admin)):
    """Hitung keunikan kunci tujuan dan baris asal yang cocok (baca-saja, lewat verifier)."""
    pool = await get_core_pool()
    try:
        return await relasi.bukti(pool, db_connection_id, payload.model_dump())
    except _GALAT_DEFINISI as e:
        raise _http_definisi(e)


@router.post("/sumber/{db_connection_id}/relasi", status_code=201)
async def simpan_relasi(db_connection_id: int, payload: RelasiPilihan, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    target = f"sumber={db_connection_id} asal={payload.dataset_asal_id} tujuan={payload.dataset_tujuan_id}"
    try:
        hasil = await relasi.simpan(pool, db_connection_id, payload.model_dump(), user.get("user_id"))
    except _GALAT_DEFINISI as e:
        await _audit(pool, user, "katalog-relasi", target, "error", str(e))
        raise _http_definisi(e)
    await _audit(pool, user, "katalog-relasi", f"{target} relasi={hasil['id']}")
    return hasil


@router.post("/relasi/{relasi_id}/status")
async def status_relasi(relasi_id: int, payload: RelasiStatus, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    target = f"relasi={relasi_id} status={payload.status}"
    try:
        hasil = await relasi.ubah_status(pool, relasi_id, payload.status, user.get("user_id"))
    except _GALAT_DEFINISI as e:
        await _audit(pool, user, "katalog-relasi-status", target, "error", str(e))
        raise _http_definisi(e)
    await _audit(pool, user, "katalog-relasi-status", target)
    return hasil


@router.delete("/relasi/{relasi_id}")
async def hapus_relasi(relasi_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        await relasi.hapus(pool, relasi_id)
    except _GALAT_DEFINISI as e:
        raise _http_definisi(e)
    await _audit(pool, user, "katalog-relasi-hapus", f"relasi={relasi_id}")
    return {"deleted": relasi_id}


# ---------------------------------------------------------------- kesiapan per domain (Fase 2.5-2.6)

class KesiapanWajib(BaseModel):
    branch_code: str = Field(min_length=1, max_length=50)
    aktif: bool


@router.get("/sumber/{db_connection_id}/kesiapan")
async def kesiapan_sumber(db_connection_id: int, user=Depends(require_platform_admin)):
    """Hitung ulang status Siap/Sebagian/Belum keempat domain beserta alasannya, dan saklar wajib tiap tenant."""
    pool = await get_core_pool()
    try:
        return await kesiapan.ringkasan_sumber(pool, db_connection_id)
    except _GALAT_DEFINISI as e:
        raise _http_definisi(e)


@router.put("/sumber/{db_connection_id}/kesiapan/wajib")
async def kesiapan_wajib(db_connection_id: int, payload: KesiapanWajib, user=Depends(require_platform_admin)):
    """Aktifkan atau matikan penolakan pertanyaan domain Belum untuk satu tenant sumber ini."""
    pool = await get_core_pool()
    target = f"sumber={db_connection_id} tenant={payload.branch_code} aktif={payload.aktif}"
    try:
        await kesiapan.ubah_wajib(pool, db_connection_id, payload.branch_code, payload.aktif)
    except _GALAT_DEFINISI as e:
        await _audit(pool, user, "katalog-kesiapan-wajib", target, "error", str(e))
        raise _http_definisi(e)
    await _audit(pool, user, "katalog-kesiapan-wajib", target)
    return {"branch_code": payload.branch_code, "kesiapan_wajib": payload.aktif}


@router.post("/dataset/{dataset_id}/sidik-tipe/terima")
async def terima_sidik_tipe(dataset_id: int, user=Depends(require_platform_admin)):
    """Terima tipe kolom saat ini sebagai acuan setelah admin memeriksa dampak perubahan skema."""
    pool = await get_core_pool()
    try:
        hasil = await kesiapan.terima_tipe(pool, dataset_id)
    except _GALAT_DEFINISI as e:
        raise _http_definisi(e)
    await _audit(pool, user, "katalog-terima-tipe", f"dataset={dataset_id}")
    return hasil
