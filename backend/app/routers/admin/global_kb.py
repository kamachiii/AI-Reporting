"""Endpoints admin untuk KB Global — sync dari Vanna API & manajemen CRUD (F3/F3.1).

KB global menyimpan deskripsi tabel, business rules, dan contoh Q→SQL yang
berlaku lintas-tenant. Data ini di-merge dengan KB per-tenant saat pipeline
chat berjalan (muat_kb_gabungan).

Semua endpoint dilindungi require_platform_admin. SQL ada di `app.services.kb_global_data` (review 4.3).
"""
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.config import settings
from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.services.vanna_sync import VannaSyncError, sync_dari_vanna
from app.services import kb_global_data as svc
from app.services.admin_audit import audit_admin
from app.services.kb_scope import global_scope_error

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Global KB"])


# ===========================================================================
# Model Pydantic (Validasi Ketat — field tak dikenal ditolak)
# ===========================================================================
class GlobalKBItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["text", "example"] = Field(
        ..., description="Jenis item: 'text' (aturan/deskripsi) atau 'example' (Q->SQL)")
    content: str = Field(..., min_length=1, description="Isi teks atau deskripsi")
    question: str | None = Field(default=None, description="Pertanyaan untuk kind='example'")
    sql_example: str | None = Field(default=None, description="Contoh SQL untuk kind='example'")
    metadata: dict | None = Field(default=None, description="Metadata JSON opsional")


class GlobalKBItemUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["text", "example"] | None = None
    content: str | None = Field(default=None, min_length=1)
    question: str | None = None
    sql_example: str | None = None
    metadata: dict | None = None


# ===========================================================================
# Endpoints
# ===========================================================================
@router.post("/global-kb/sync")
@audit_admin("global-kb-sync")
async def sync_global_kb(user: dict = Depends(require_platform_admin)):
    """Trigger sinkronisasi KB global dari registry skema.

    Proses: fetch semua items (paginated) → upsert ke tabel
    global_knowledge_base → hapus orphan → kembalikan statistik.
    Idempoten: menjalankan berkali-kali aman.
    """
    if not settings.vanna_api_url:
        raise HTTPException(
            status_code=400,
            detail="URL registry skema belum dikonfigurasi di .env backend.")
    try:
        pool = await get_core_pool()
        stats = await sync_dari_vanna(
            pool,
            settings.vanna_api_url,
            settings.vanna_api_user,
            settings.vanna_api_password)
        return {
            "message": "Sinkronisasi kamus skema berhasil",
            "stats": stats,
        }
    except VannaSyncError as e:
        logger.error(f"Sinkronisasi kamus skema gagal: {e}")
        raise HTTPException(status_code=502,
                            detail=f"Gagal melakukan sinkronisasi kamus skema: {e}")


@router.get("/global-kb/stats")
async def global_kb_stats(user: dict = Depends(require_platform_admin)):
    """Statistik KB global (total items, per kind)."""
    pool = await get_core_pool()
    return {**await svc.statistik(pool), "vanna_url": settings.vanna_api_url or "(belum dikonfigurasi)"}


@router.get("/global-kb/items")
async def list_global_kb_items(kind: str | None = None,
                               q: str | None = None,
                               limit: int = 25,
                               offset: int = 0,
                               user: dict = Depends(require_platform_admin)):
    """List items KB global dengan pagination & filter opsional."""
    pool = await get_core_pool()
    return await svc.daftar_item(pool, kind, q, limit, offset)


@router.post("/global-kb/items", status_code=201)
@audit_admin("global-kb-create", target="result.item.id")
async def create_global_kb_item(payload: GlobalKBItemCreate,
                                user: dict = Depends(require_platform_admin)):
    """Buat item KB global baru secara manual."""
    scope_error=global_scope_error(payload.model_dump())
    if scope_error:raise HTTPException(status_code=422,detail=scope_error)
    pool = await get_core_pool()
    item = await svc.buat_item(pool, kind=payload.kind, content=payload.content, question=payload.question,
                               sql_example=payload.sql_example, metadata=payload.metadata)
    return {"message": "Item KB global berhasil dibuat", "item": item}


@router.get("/global-kb/items/{item_id}")
async def get_global_kb_item(item_id: int,
                             user: dict = Depends(require_platform_admin)):
    """Ambil detail satu item KB global berdasarkan ID."""
    pool = await get_core_pool()
    with galat_http():
        return await svc.ambil_item(pool, item_id)


@router.put("/global-kb/items/{item_id}")
@audit_admin("global-kb-update", target="item_id")
async def update_global_kb_item(item_id: int,
                                payload: GlobalKBItemUpdate,
                                user: dict = Depends(require_platform_admin)):
    """Update item KB global existing."""
    pool = await get_core_pool()
    with galat_http():
        item = await svc.ubah_item(pool, item_id, payload)
    return {"message": f"Item KB global #{item_id} berhasil diperbarui", "item": item}


@router.delete("/global-kb/items/{item_id}")
@audit_admin("global-kb-delete", target="item_id")
async def delete_global_kb_item(item_id: int,
                                user: dict = Depends(require_platform_admin)):
    """Hapus item KB global berdasarkan ID."""
    pool = await get_core_pool()
    with galat_http():
        await svc.hapus_item(pool, item_id)
    return {"message": f"Item KB global #{item_id} berhasil dihapus"}
