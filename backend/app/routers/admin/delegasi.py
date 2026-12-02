"""Admin sistem: delegasi wewenang (admin platform & admin perusahaan).

Bentuk tabel mengikuti sistem PKL hasil restore (platform_admins &
company_admin_assignments) — lihat migrasi 033. Hanya admin sistem yang
boleh mengangkat/mencabut; pengangkatan admin platform sendiri (root)
hanya oleh akun role 'admin'.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.database import get_core_pool
from app.core.security import require_platform_admin
from app.services.chat_pipeline import tulis_audit

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["Admin - Delegasi"])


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


class PlatformAdminBuat(BaseModel):
    user_id: int


class CompanyAdminBuat(BaseModel):
    user_id: int
    company_code: str = Field(min_length=1, max_length=32)
    # Wilayah admin. Kosong = admin perusahaan (seluruh cabang perusahaannya);
    # terisi = admin cabang (tepat cabang-cabang itu). Keputusan pemilik
    # 2026-11-16: keduanya peran yang sama, hanya wilayahnya berbeda.
    branch_codes: list[str] = Field(default_factory=list)


@router.get("/platform-admins")
async def daftar_platform_admin(user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    # Hanya baris yang benar-benar berlaku. Baris nonaktif cuma riwayat, dan
    # akun yang punya penugasan perusahaan aktif tidak boleh tampil sebagai
    # admin platform: resolver memperlakukannya sebagai admin perusahaan, jadi
    # menampilkannya di sini membuat layar berbohong soal tingkatnya.
    baris = await pool.fetch(
        "SELECT pa.user_id, u.username, u.role, pa.is_active, pa.created_at "
        "FROM platform_admins pa JOIN users u ON u.id = pa.user_id "
        "WHERE pa.is_active AND u.is_active "
        "AND NOT EXISTS (SELECT 1 FROM company_admin_assignments ca "
        "                WHERE ca.user_id = pa.user_id AND ca.is_active) "
        "ORDER BY u.username")
    return {"items": [dict(row) for row in baris]}


_SQL_KUNCI_TARGET = "SELECT id, username, role, is_active FROM users WHERE id = $1 FOR UPDATE"


@router.post("/platform-admins", status_code=201)
async def angkat_platform_admin(payload: PlatformAdminBuat,
                                user=Depends(require_platform_admin)):
    if not user.get("is_root_admin"):
        raise HTTPException(
            status_code=403,
            detail="Hanya akun admin utama yang boleh mengangkat admin platform.")
    pool = await get_core_pool()
    async with pool.acquire() as conn, conn.transaction():
        # Kunci baris user: pengangkatan dua tingkat yang berjalan bersamaan untuk akun yang sama diserialkan,
        # sehingga pemeriksaan tingkat lawan di bawah tidak bisa dilewati balapan (review 1.16).
        target = await conn.fetchrow(_SQL_KUNCI_TARGET, payload.user_id)
        if not target:
            raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan.")
        if not target["is_active"]:
            raise HTTPException(status_code=400, detail="Pengguna sedang nonaktif.")
        # Dua tingkat admin tidak boleh dipegang satu akun: tingkat tertinggi selalu
        # menang, jadi admin perusahaan yang juga admin platform kehilangan batas
        # perusahaannya tanpa terlihat. Lepas dulu penugasan perusahaannya.
        perusahaan = await conn.fetchval(
            "SELECT count(*) FROM company_admin_assignments "
            "WHERE user_id = $1 AND is_active", payload.user_id)
        if perusahaan:
            raise HTTPException(
                status_code=400,
                detail=(f"{target['username']} masih admin perusahaan aktif. "
                        "Cabut dulu penugasan perusahaannya sebelum diangkat "
                        "sebagai admin platform."))
        await conn.execute(
            "INSERT INTO platform_admins (user_id, is_active, granted_by) "
            "VALUES ($1, TRUE, $2) "
            "ON CONFLICT (user_id) DO UPDATE SET is_active = TRUE, "
            "granted_by = EXCLUDED.granted_by, updated_at = now()",
            payload.user_id, user.get("user_id"))
    await _audit(pool, user, "platform-admin-bootstrap",
                 f"target_user_id={payload.user_id} username={target['username']}")
    return {"user_id": payload.user_id, "username": target["username"],
            "is_active": True}


@router.delete("/platform-admins/{user_id}")
async def cabut_platform_admin(user_id: int, user=Depends(require_platform_admin)):
    if not user.get("is_root_admin"):
        raise HTTPException(
            status_code=403,
            detail="Hanya akun admin utama yang boleh mencabut admin platform.")
    pool = await get_core_pool()
    target = await pool.fetchrow(
        "SELECT id, username FROM users WHERE id = $1", user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan.")
    await pool.execute(
        "UPDATE platform_admins SET is_active = FALSE, updated_at = now() "
        "WHERE user_id = $1", user_id)
    await _audit(pool, user, "platform-admin-revoked",
                 f"target_user_id={user_id} username={target['username']}")
    return {"user_id": user_id, "is_active": False}


@router.get("/company-admins")
async def daftar_company_admin(company_code: str | None = None,
                               user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    syarat = ["ca.is_active", "u.is_active"]
    nilai: list = []
    if company_code:
        nilai.append(company_code)
        syarat.append(f"ca.company_code = ${len(nilai)}")
    baris = await pool.fetch(
        "SELECT ca.user_id, u.username, ca.company_code, c.name AS company_name, "
        "       ca.is_active, ca.created_at, ca.branch_codes "
        "FROM company_admin_assignments ca "
        "JOIN users u ON u.id = ca.user_id "
        "LEFT JOIN companies c ON c.code = ca.company_code "
        f"WHERE {' AND '.join(syarat)} "
        "ORDER BY c.name, u.username", *nilai)
    return {"items": [dict(row) for row in baris]}


@router.post("/company-admins", status_code=201)
async def angkat_company_admin(payload: CompanyAdminBuat,
                               user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    target = await pool.fetchrow(
        "SELECT id, username, is_active FROM users WHERE id = $1", payload.user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan.")
    if not target["is_active"]:
        raise HTTPException(status_code=400, detail="Pengguna sedang nonaktif.")
    perusahaan = await pool.fetchval(
        "SELECT 1 FROM companies WHERE code = $1 AND is_active = TRUE",
        payload.company_code)
    if not perusahaan:
        raise HTTPException(status_code=404,
                            detail=f"Perusahaan '{payload.company_code}' tidak aktif.")
    # Setiap cabang yang menjadi wilayah admin harus benar-benar milik perusahaan
    # itu; tanpa pemeriksaan ini admin sistem bisa menulis kode cabang perusahaan
    # lain dan wilayahnya menjadi tidak bermakna.
    from app.services.wilayah_admin import validasi_cabang_perusahaan  # noqa: PLC0415
    wilayah = await validasi_cabang_perusahaan(
        pool, payload.company_code, payload.branch_codes)
    async with pool.acquire() as conn, conn.transaction():
        terkunci = await conn.fetchrow(_SQL_KUNCI_TARGET, payload.user_id)
        if not terkunci or not terkunci["is_active"]:
            raise HTTPException(status_code=400, detail="Pengguna sedang nonaktif.")
        # Arah sebaliknya dari aturan satu tingkat: admin root/platform tidak boleh sekaligus admin perusahaan.
        if terkunci["role"] == "admin" or await conn.fetchval(
                "SELECT 1 FROM platform_admins WHERE user_id = $1 AND is_active", payload.user_id):
            raise HTTPException(
                status_code=400,
                detail=(f"{target['username']} adalah admin sistem. Cabut dulu peran admin "
                        "platformnya sebelum diangkat sebagai admin perusahaan."))
        await conn.execute(
            "INSERT INTO company_admin_assignments "
            "  (user_id, company_code, is_active, granted_by_user_id, branch_codes) "
            "VALUES ($1, $2, TRUE, $3, $4) "
            "ON CONFLICT (user_id, company_code) DO UPDATE SET is_active = TRUE, "
            "granted_by_user_id = EXCLUDED.granted_by_user_id, "
            "branch_codes = EXCLUDED.branch_codes, updated_at = now()",
            payload.user_id, payload.company_code, user.get("user_id"), wilayah)
    await _audit(pool, user, "company-admin-granted",
                 f"target_user_id={payload.user_id} username={target['username']} "
                 f"company_code={payload.company_code} "
                 f"wilayah={','.join(wilayah) or 'seluruh perusahaan'}")
    return {"user_id": payload.user_id, "username": target["username"],
            "company_code": payload.company_code, "is_active": True,
            "branch_codes": wilayah}


@router.delete("/company-admins/{user_id}/{company_code}")
async def cabut_company_admin(user_id: int, company_code: str,
                              user=Depends(require_platform_admin)):
    pool = await get_core_pool()
    target = await pool.fetchrow(
        "SELECT id, username FROM users WHERE id = $1", user_id)
    if not target:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan.")
    await pool.execute(
        "UPDATE company_admin_assignments SET is_active = FALSE, "
        "updated_at = now() WHERE user_id = $1 AND company_code = $2",
        user_id, company_code)
    await _audit(pool, user, "company-admin-revoked",
                 f"target_user_id={user_id} username={target['username']} "
                 f"company_code={company_code}")
    return {"user_id": user_id, "company_code": company_code, "is_active": False}
