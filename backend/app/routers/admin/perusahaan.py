"""Admin perusahaan: susun role & pilih kategori untuk perusahaannya.

Batas wewenang (keputusan domain):
  - hanya perusahaan yang ditugaskan lewat company_admin_assignments;
  - role boleh milik platform (dipakai bersama) atau role lokal perusahaan;
  - hak kategori role bisa dibedakan per cabang (branch_code opsional);
  - admin perusahaan TIDAK melihat daftar objek — hanya nama kategori.
Admin platform lolos untuk semua perusahaan (pengawasan).
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import get_core_pool
from app.core.security import require_company_admin
from app.services import kategori_akses as svc
from app.services.chat_pipeline import tulis_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/perusahaan", tags=["Admin - Perusahaan"])

_GALAT = (svc.KategoriBentrok, svc.KategoriTidakAda, svc.KategoriTidakValid)


def _http(e: Exception) -> HTTPException:
    if isinstance(e, svc.KategoriBentrok):
        return HTTPException(status_code=409, detail=str(e))
    if isinstance(e, svc.KategoriTidakAda):
        return HTTPException(status_code=404, detail=str(e))
    return HTTPException(status_code=400, detail=str(e))


def _pastikan_perusahaan(user, company_code: str) -> None:
    companies = user.get("companies")
    if companies is not None and company_code not in companies:
        raise HTTPException(
            status_code=403,
            detail="Perusahaan di luar wewenang admin ini.")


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


class RoleBuat(BaseModel):
    company_code: str = Field(min_length=1, max_length=32)
    role: str = Field(min_length=2, max_length=64)
    label: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=500)


class GrantKategori(BaseModel):
    company_code: str = Field(min_length=1, max_length=32)
    branch_code: str | None = Field(default=None, max_length=32)
    # kategori_ids = bentuk lama (dianggap izin) untuk kompatibilitas klien.
    kategori_ids: list[int] = Field(default_factory=list, max_length=2000)
    izin_ids: list[int] | None = Field(default=None, max_length=2000)
    tolak_ids: list[int] = Field(default_factory=list, max_length=2000)


@router.get("/ringkasan")
async def ringkasan(user=Depends(require_company_admin)):
    """Perusahaan yang dikelola + statistik ringkas (tanpa detail objek)."""
    pool = await get_core_pool()
    baris = await pool.fetch(
        "SELECT c.code, c.name, "
        "  (SELECT count(*) FROM branches b "
        "   WHERE b.company_code = c.code AND b.is_active) AS cabang, "
        "  (SELECT count(*) FROM role_registry r "
        "   WHERE r.company_code = c.code AND r.is_active) AS role_lokal "
        "FROM companies c WHERE c.is_active ORDER BY c.name")
    scope = user.get("companies")
    items = [dict(row) for row in baris
             if scope is None or row["code"] in scope]
    return {"items": items,
            "semua_perusahaan": scope is None}


@router.get("/katalog-kategori")
async def katalog_kategori(user=Depends(require_company_admin)):
    """Nama kategori (pohon) untuk dipilih saat menyusun role.

    Tidak memuat daftar objek/tabel/kolom — sesuai keputusan domain.
    """
    pool = await get_core_pool()
    baris = await svc.muat_pohon(pool, hanya_aktif=True)
    ringkas = [{"id": row["id"], "kode": row["kode"], "nama": row["nama"],
                "deskripsi": row.get("deskripsi", ""),
                "parent_id": row.get("parent_id"),
                "urutan": row.get("urutan", 0),
                "lapisan": svc.lapisan_kategori(row["kode"])} for row in baris]
    return {"items": svc.susun_pohon(ringkas), "total": len(ringkas)}


@router.get("/cabang")
async def daftar_cabang(company_code: str,
                        user=Depends(require_company_admin)):
    _pastikan_perusahaan(user, company_code)
    pool = await get_core_pool()
    baris = await pool.fetch(
        "SELECT code, name, address, is_active FROM branches "
        "WHERE company_code = $1 ORDER BY name", company_code)
    return {"items": [dict(row) for row in baris]}


@router.get("/pengguna")
async def daftar_pengguna(company_code: str,
                          user=Depends(require_company_admin)):
    """Pengguna yang punya role di perusahaan ini (baca saja untuk kini)."""
    _pastikan_perusahaan(user, company_code)
    pool = await get_core_pool()
    baris = await pool.fetch(
        "SELECT u.id, u.username, u.role, u.is_active, ucr.role AS role_bisnis, "
        "       ucr.branch_codes "
        "FROM user_company_roles ucr JOIN users u ON u.id = ucr.user_id "
        "WHERE ucr.company_code = $1 ORDER BY u.username", company_code)
    return {"items": [dict(row) for row in baris]}


@router.get("/roles")
async def daftar_role(company_code: str, user=Depends(require_company_admin)):
    _pastikan_perusahaan(user, company_code)
    pool = await get_core_pool()
    roles = await svc.role_untuk_perusahaan(pool, company_code)
    for role in roles:
        role["kategori"] = await svc.muat_grant_role(
            pool, role=role["role"], company_code=company_code)
    return {"items": roles}


@router.post("/roles", status_code=201)
async def buat_role(payload: RoleBuat, user=Depends(require_company_admin)):
    _pastikan_perusahaan(user, payload.company_code)
    pool = await get_core_pool()
    try:
        hasil = await svc.buat_role_perusahaan(
            pool, role=payload.role, label=payload.label,
            deskripsi=payload.description, company_code=payload.company_code,
            user_id=user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "role-perusahaan-create", payload.role,
                     "error", str(e))
        raise _http(e)
    await _audit(pool, user, "role-perusahaan-create",
                 f"{payload.company_code}:{hasil['role']}")
    return hasil


@router.get("/roles/{role}/kategori")
async def lihat_grant_role(role: str, company_code: str,
                           user=Depends(require_company_admin)):
    _pastikan_perusahaan(user, company_code)
    pool = await get_core_pool()
    roles = await svc.role_untuk_perusahaan(pool, company_code)
    if role not in {r["role"] for r in roles}:
        raise HTTPException(status_code=404,
                            detail=f"Role '{role}' tidak dikelola perusahaan ini.")
    grant = await svc.muat_grant_role(pool, role=role,
                                      company_code=company_code)
    return {"role": role, "company_code": company_code, **grant}


@router.put("/roles/{role}/kategori")
async def atur_grant_role(role: str, payload: GrantKategori,
                          user=Depends(require_company_admin)):
    _pastikan_perusahaan(user, payload.company_code)
    pool = await get_core_pool()
    roles = await svc.role_untuk_perusahaan(pool, payload.company_code)
    if role not in {r["role"] for r in roles}:
        raise HTTPException(status_code=404,
                            detail=f"Role '{role}' tidak dikelola perusahaan ini.")
    if payload.branch_code:
        cabang = await pool.fetchval(
            "SELECT 1 FROM branches WHERE code = $1 AND company_code = $2 "
            "AND is_active = TRUE", payload.branch_code, payload.company_code)
        if not cabang:
            raise HTTPException(
                status_code=404,
                detail=f"Cabang '{payload.branch_code}' tidak ada di perusahaan ini.")
    try:
        hasil = await svc.simpan_grant_role(
            pool, role=role, company_code=payload.company_code,
            branch_code=payload.branch_code,
            kategori_ids=payload.kategori_ids,
            izin_ids=payload.izin_ids, tolak_ids=payload.tolak_ids,
            user_id=user.get("user_id"))
    except _GALAT as e:
        await _audit(pool, user, "role-kategori-set",
                     f"{payload.company_code}:{role}:" 
                     f"{payload.branch_code or '*'}", "error", str(e))
        raise _http(e)
    target = (f"{payload.company_code}:{role}:"
              f"{payload.branch_code or '*'} "
              f"izin={len(hasil.get('izin_ids') or [])} "
              f"tolak={len(hasil.get('tolak_ids') or [])}")
    await _audit(pool, user, "role-kategori-set", target)
    return hasil
