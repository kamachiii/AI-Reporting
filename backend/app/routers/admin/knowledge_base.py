"""Endpoints admin untuk Knowledge Base tenant (F2.0).

KB adalah lapisan semantik per tenant (docs/PERANCANGAN-PIPELINE-AI.md §3)
yang disimpan di kolom JSONB tenants.knowledge_base. Validasi bentuk data
didelegasikan penuh ke app/services/knowledge_base.py; endpoint ini hanya
mengatur akses; SQL penyimpanan ada di service yang sama (review 4.3).
"""
import logging

from fastapi import APIRouter, Depends, HTTPException

from app.core.database import get_core_pool
from app.core.galat_http import galat_http
from app.core.security import require_platform_admin
from app.services.knowledge_base import ambil_baris_kb_tenant, parse_stored_kb, simpan_kb_tenant, validate_kb
from app.services.admin_audit import audit_admin
from app.services.kb_bentrok_katalog import bentrok_kb_tenant, istilah_kb

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Knowledge Base"])


async def _get_tenant_row(pool, branch_code: str):
    """Ambil baris tenant; 404 dengan pesan jelas bila cabang/belum terhubung."""
    with galat_http():
        return await ambil_baris_kb_tenant(pool, branch_code)


def _ringkas_kb(kb: dict) -> dict:
    """Ringkasan jumlah entri per bagian — untuk metadata 'perubahan'."""
    return {
        "glossary": len(kb.get("glossary", [])),
        "catatan_kolom": len(kb.get("catatan_kolom", {})),
        "nilai_map": len(kb.get("nilai_map", {})),
        "contoh_tanya": len(kb.get("contoh_tanya", [])),
        "tabel_dilarang": len(kb.get("tabel_dilarang", [])),
    }


def _validate_for_branch(payload: dict, branch_code: str):
    """Dry-run and save must report the same owned-document validation errors."""
    clean, errors = validate_kb(payload)
    for item in clean.get('knowledge_items', []):
        # Structural errors have already been collected. Do not dereference
        # malformed metadata and turn a correct 422 into an application error.
        if not isinstance(item, dict):
            continue
        metadata = item.get('metadata')
        if isinstance(metadata, dict) and metadata.get('branch_code') != branch_code:
            errors.append('knowledge_items: cabang item harus sama dengan cabang yang disimpan')
    return clean, errors


@router.get("/tenants/{branch_code}/knowledge-base")
async def get_knowledge_base(branch_code: str, user: dict = Depends(require_platform_admin)):
    """KB saat ini milik tenant (atau struktur kosong bila belum diisi) + metadata."""
    pool = await get_core_pool()
    row = await _get_tenant_row(pool, branch_code)
    kb = parse_stored_kb(row["knowledge_base"])
    updated_at = row["updated_at"]
    return {
        "branch_code": branch_code,
        "knowledge_base": kb,
        # updated_at menyatu dengan perubahan DB tenant lain — bila kolom
        # belum pernah disentuh, tetap tampil sebagai waktu update terakhir.
        "updated_at": updated_at.isoformat() if updated_at else None,
        "sumber": "tersimpan" if row["knowledge_base"] is not None else "default",
    }


@router.put("/tenants/{branch_code}/knowledge-base")
@audit_admin("tenant-kb-save", target="branch_code", branch="branch_code")
async def put_knowledge_base(branch_code: str, payload: dict,
                             user: dict = Depends(require_platform_admin)):
    """Simpan KB tenant: validate -> UPDATE parameterized -> kembalikan hasil."""
    clean, errors = _validate_for_branch(payload, branch_code)
    if errors:
        raise HTTPException(status_code=422, detail={
            "message": "Knowledge base tidak valid",
            "errors": errors,
        })
    pool = await get_core_pool()
    old_row = await _get_tenant_row(pool, branch_code)
    lama = parse_stored_kb(old_row["knowledge_base"])

    await simpan_kb_tenant(pool, branch_code, clean)

    # Ringkasan perubahan: bagian mana yang berisi + jumlah entri lama -> baru.
    ringkas_lama, ringkas_baru = _ringkas_kb(lama), _ringkas_kb(clean)
    sections_berubah = [k for k in ringkas_baru if ringkas_lama[k] != ringkas_baru[k]]
    return {
        "message": f"Knowledge base cabang {branch_code} berhasil disimpan",
        "knowledge_base": clean,
        # Istilah yang mendefinisikan ulang metrik katalog: disimpan, tetapi admin diberi tahu.
        "peringatan": await bentrok_kb_tenant(pool, branch_code, clean),
        "perubahan": {
            "sections_berubah": sections_berubah,
            "sebelum": ringkas_lama,
            "sesudah": ringkas_baru,
        },
    }


@router.post("/tenants/{branch_code}/knowledge-base/validate")
async def validate_knowledge_base(branch_code: str, payload: dict,
                                  user: dict = Depends(require_platform_admin)):
    """Dry-run validasi KB: TIDAK menyimpan apa pun, TIDAK menyentuh DB tenant.

    Dipakai tombol 'Validasi' di form admin; juga berguna untuk pemeriksaan
    massal via API. Return {ok, errors, peringatan} — errors kosong berarti valid; peringatan (istilah yang
    bentrok dengan metrik katalog disahkan) tidak menghalangi penyimpanan. Hanya membaca core DB.
    """
    clean, errors = _validate_for_branch(payload, branch_code)
    peringatan = [] if errors or not istilah_kb(clean) else await bentrok_kb_tenant(await get_core_pool(), branch_code, clean)
    return {"ok": len(errors) == 0, "errors": errors, "peringatan": peringatan}
