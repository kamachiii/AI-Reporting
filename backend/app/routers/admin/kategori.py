"""Admin sistem: katalog kategori & pemetaan objek per sumber (migrasi 033).

Keputusan domain: pembuatan/ubah/hapus kategori hanya admin sistem.
Admin perusahaan hanya MEMILIH kategori saat menyusun role dan tidak
melihat daftar objek (tabel/kolom) milik sumber data.
"""
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.core.database import get_core_pool
from app.core.security import require_platform_admin
from app.services import kategori_akses as svc
from app.services.chat_pipeline import tulis_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/kategori", tags=["Admin - Kategori Akses"])

_GALAT = (svc.KategoriBentrok, svc.KategoriTidakAda, svc.KategoriTidakValid)


def _http(e: Exception) -> HTTPException:
    if isinstance(e, svc.KategoriBentrok):
        return HTTPException(status_code=409, detail=str(e))
    if isinstance(e, svc.KategoriTidakAda):
        return HTTPException(status_code=404, detail=str(e))
    return HTTPException(status_code=400, detail=str(e))


async def _audit(pool, user, aksi: str, target: str,
                 status: str = "success", detail: str | None = None) -> None:
    try:
        await tulis_audit(
            pool, user_id=(user or {}).get("user_id"),
            branch_code="GLOBAL", prompt_text=f"[{aksi}] {target}",
            ai_json_filter={"category": "admin", "aksi": aksi},
            generated_sql=None, execution_time_ms=None,
            status=status, error_message=detail)
    except Exception as e:
        logger.error("audit %s gagal: %s", aksi, e)


class KategoriBuat(BaseModel):
    nama: str = Field(min_length=1, max_length=160)
    kode: str | None = Field(default=None, max_length=160)
    deskripsi: str = Field(default="", max_length=500)
    parent_id: int | None = None
    urutan: int = 0


class KategoriUbah(BaseModel):
    nama: str | None = Field(default=None, max_length=160)
    deskripsi: str | None = Field(default=None, max_length=500)
    parent_id: int | None = None
    ubah_parent: bool = False
    urutan: int | None = None
    is_active: bool | None = None


class ObjekPeta(BaseModel):
    tipe: Literal["tabel", "view", "kolom"]
    tabel: str = Field(min_length=1, max_length=128)
    kolom: str | None = Field(default=None, max_length=128)


class PemetaanBulk(BaseModel):
    kategori_id: int
    objek: list[ObjekPeta] = Field(min_length=1, max_length=5000)
    ganti: bool = True


class PemetaanHapus(BaseModel):
    objek: list[ObjekPeta] = Field(min_length=1, max_length=5000)


class ModeSumber(BaseModel):
    mode: Literal["lama", "kategori"]


@router.get("")
async def daftar_kategori(user=Depends(require_platform_admin)):
    """Pohon kategori (kedalaman bebas) + jumlah objek terpetakan per node."""
    pool = await get_core_pool()
    baris = await svc.muat_pohon(pool)
    pohon = svc.susun_pohon(baris)
    jumlah = await svc.jumlah_objek_per_kategori(pool)

    def tempel(nodes: list[dict]) -> None:
        for node in nodes:
            node["objek_jumlah"] = jumlah.get(node["id"], 0)
            tempel(node.get("children") or [])

    tempel(pohon)
    return {"items": pohon, "total": len(baris)}


@router.post("", status_code=201)
async def buat_kategori(payload: KategoriBuat,
                        user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    kode = payload.kode or svc.usulkan_kode(payload.nama)
    try:
        hasil = await svc.buat_kategori(
            pool, kode=kode, nama=payload.nama, deskripsi=payload.deskripsi,
            parent_id=payload.parent_id, urutan=payload.urutan,
            user_id=user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "kategori-create", payload.nama, "error", str(e))
        raise _http(e)
    await _audit(pool, user, "kategori-create", hasil["kode"])
    return hasil


@router.put("/{kategori_id}")
async def ubah_kategori(kategori_id: int, payload: KategoriUbah,
                        user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        hasil = await svc.ubah_kategori(
            pool, kategori_id=kategori_id, nama=payload.nama,
            deskripsi=payload.deskripsi, parent_id=payload.parent_id,
            ubah_parent=payload.ubah_parent, urutan=payload.urutan,
            is_active=payload.is_active, user_id=user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "kategori-update", str(kategori_id),
                     "error", str(e))
        raise _http(e)
    await _audit(pool, user, "kategori-update", hasil.get("kode", str(kategori_id)))
    return hasil


@router.delete("/{kategori_id}")
async def hapus_kategori(kategori_id: int, user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        await svc.hapus_kategori(pool, kategori_id=kategori_id)
    except _GALAT as e:
        await _audit(pool, user, "kategori-delete", str(kategori_id),
                     "error", str(e))
        raise _http(e)
    await _audit(pool, user, "kategori-delete", str(kategori_id))
    return {"deleted": kategori_id}


@router.get("/sumber")
async def daftar_sumber(user=Depends(require_platform_admin)):
    """Sumber data aktif: mode izin + ringkasan pemetaan (tanpa kredensial)."""
    pool = await get_core_pool()
    baris = await pool.fetch(
        "SELECT dc.id, dc.name, dc.db_engine, dc.db_name, "
        "       coalesce(s.mode, 'lama') AS mode, s.activated_at "
        "FROM db_connections dc "
        "LEFT JOIN sumber_kategori_aktif s ON s.db_connection_id = dc.id "
        "WHERE dc.is_active = TRUE ORDER BY dc.id")
    items = []
    for row in baris:
        item = dict(row)
        item["ringkasan"] = await svc.ringkasan_sumber(pool, row["id"])
        items.append(item)
    return {"items": items}


@router.get("/sumber/{db_connection_id}/ringkasan")
async def ringkasan_sumber(db_connection_id: int,
                           user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    hasil = await svc.ringkasan_sumber(pool, db_connection_id)
    return {"db_connection_id": db_connection_id, **hasil}


@router.get("/sumber/{db_connection_id}/katalog")
async def katalog_objek(db_connection_id: int, cari: str | None = None,
                        hanya_belum: bool = False, tipe: str | None = None,
                        limit: int = 200, offset: int = 0,
                        user=Depends(require_platform_admin)):
    """Katalog objek sumber + status pemetaan (termasuk yang belum dipetakan)."""
    pool = await get_core_pool()
    try:
        return await svc.katalog_objek(
            pool, db_connection_id=db_connection_id, cari=cari,
            hanya_belum=hanya_belum, tipe=tipe, limit=limit, offset=offset)
    except _GALAT as e:
        raise _http(e)


@router.get("/sumber/{db_connection_id}/objek")
async def cari_objek(db_connection_id: int, cari: str | None = None,
                     kategori_id: int | None = None,
                     kategori_ids: str | None = None,
                     tipe: str | None = None,
                     limit: int = 200, offset: int = 0,
                     user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    # Daftar id dikirim sebagai "1,2,3" agar tidak bergantung pada gaya
    # serialisasi array axios/fetch di sisi klien.
    ids = None
    if kategori_ids:
        try:
            ids = [int(bagian) for bagian in kategori_ids.split(",") if bagian.strip()]
        except ValueError:
            raise HTTPException(status_code=400,
                                detail="kategori_ids harus berupa daftar angka dipisah koma.")
        if len(ids) > 500:
            raise HTTPException(status_code=400,
                                detail="Maksimal 500 kategori per permintaan.")
    try:
        return await svc.cari_objek(
            pool, db_connection_id=db_connection_id, cari=cari,
            kategori_id=kategori_id, kategori_ids=ids,
            tipe=tipe, limit=limit, offset=offset)
    except _GALAT as e:
        raise _http(e)


@router.post("/sumber/{db_connection_id}/pemetaan")
async def petakan_objek(db_connection_id: int, payload: PemetaanBulk,
                        user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        hasil = await svc.tetapkan_objek(
            pool, db_connection_id=db_connection_id,
            kategori_id=payload.kategori_id,
            objek_list=[o.model_dump() for o in payload.objek],
            user_id=user.get("user_id"), ganti=payload.ganti)
    except _GALAT as e:
        await _audit(pool, user, "kategori-peta-objek",
                     f"sumber={db_connection_id} n={len(payload.objek)}",
                     "error", str(e))
        raise _http(e)
    await _audit(pool, user, "kategori-peta-objek",
                 f"sumber={db_connection_id} kategori={payload.kategori_id} "
                 f"n={len(payload.objek)}")
    return hasil


@router.delete("/sumber/{db_connection_id}/pemetaan")
async def lepas_pemetaan(db_connection_id: int, payload: PemetaanHapus,
                         user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        total = await svc.hapus_pemetaan(
            pool, db_connection_id=db_connection_id,
            objek_list=[o.model_dump() for o in payload.objek])
    except _GALAT as e:
        raise _http(e)
    await _audit(pool, user, "kategori-lepas-objek",
                 f"sumber={db_connection_id} n={len(payload.objek)} dilepas={total}")
    return {"diminta": len(payload.objek), "dilepas": total}


@router.get("/sumber/{db_connection_id}/pratinjau-aktivasi")
async def pratinjau_aktivasi(db_connection_id: int,
                             branch_code: str | None = Query(None),
                             user=Depends(require_platform_admin)):
    """Dampak aktivasi mode kategori per role (tanpa mengubah apa pun).

    `branch_code` opsional: karena cabang boleh mencabut kategori, angka
    tingkat perusahaan tidak berlaku untuk cabang yang mencabut.
    """
    pool = await get_core_pool()
    skema = await svc.skema_tabel_sumber(pool, db_connection_id)
    if branch_code:
        ada = await pool.fetchval(
            "SELECT 1 FROM branches WHERE code = $1 AND is_active = TRUE",
            branch_code)
        if not ada:
            raise HTTPException(status_code=404, detail="Cabang tidak ditemukan")
    hasil = await svc.pratinjau_aktivasi(
        pool, db_connection_id=db_connection_id, skema_tabel=skema,
        branch_code=branch_code or None)
    return {"db_connection_id": db_connection_id, **hasil}


@router.put("/sumber/{db_connection_id}/mode")
async def ubah_mode(db_connection_id: int, payload: ModeSumber,
                    user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    try:
        hasil = await svc.set_mode_sumber(
            pool, db_connection_id=db_connection_id, mode=payload.mode,
            user_id=user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "kategori-mode-sumber",
                     f"sumber={db_connection_id}->{payload.mode}", "error", str(e))
        raise _http(e)
    await _audit(pool, user, "kategori-mode-sumber",
                 f"sumber={db_connection_id}->{payload.mode}")
    return hasil
