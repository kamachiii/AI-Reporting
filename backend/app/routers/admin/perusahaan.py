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
from pydantic import BaseModel, EmailStr, Field

from app.core.database import get_core_pool
from app.core.security import require_company_admin
from app.services import kategori_akses as svc
from app.services import pengguna_admin as psvc
from app.services.chat_pipeline import tulis_audit
from app.services.glosarium_perusahaan import muat_glosarium, simpan_glosarium
from app.services.knowledge_base import validasi_glosarium
from app.services.wilayah_admin import (
    pastikan_cabang_tertulis, pastikan_wilayah, sempitkan,
    validasi_cabang_perusahaan, wilayah_admin,
)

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
    """Pertahankan nama lama; aturannya sekarang satu di wilayah_admin."""
    pastikan_wilayah(user, company_code)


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


class PenggunaBuat(BaseModel):
    """Akun baru di dalam wilayah admin perusahaan/cabang."""
    username: str = Field(min_length=3, max_length=100)
    password: str = Field(min_length=psvc.SANDI_MINIMAL, max_length=200)
    email: EmailStr | None = None
    company_code: str = Field(min_length=1, max_length=32)
    role: str = Field(default="user", min_length=2, max_length=64)
    branch_codes: list[str] = Field(default_factory=list)


class PenggunaUbah(BaseModel):
    """Ubah akun. Field None berarti tidak diubah."""
    company_code: str = Field(min_length=1, max_length=32)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=psvc.SANDI_MINIMAL,
                                 max_length=200)
    role: str | None = Field(default=None, min_length=2, max_length=64)
    branch_codes: list[str] | None = None


class PenggunaStatus(BaseModel):
    company_code: str = Field(min_length=1, max_length=32)
    is_active: bool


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
                "urutan": row.get("urutan", 0)} for row in baris]
    return {"items": svc.susun_pohon(ringkas), "total": len(ringkas)}


@router.get("/cabang")
async def daftar_cabang(company_code: str,
                        user=Depends(require_company_admin)):
    """Cabang yang boleh diatur admin ini (bukan seluruh cabang perusahaan)."""
    wilayah = pastikan_wilayah(user, company_code)
    pool = await get_core_pool()
    baris = await pool.fetch(
        "SELECT code, name, address, is_active FROM branches "
        "WHERE company_code = $1 AND ($2::text[] IS NULL OR code = ANY($2)) "
        "ORDER BY name", company_code, wilayah)
    return {"items": [dict(row) for row in baris],
            "wilayah": wilayah,  # None = seluruh cabang perusahaan
            "admin_cabang": bool(wilayah)}


@router.get("/pengguna")
async def daftar_pengguna(company_code: str, branch_code: str | None = None,
                          user=Depends(require_company_admin)):
    """Pengguna yang punya role di perusahaan ini, disaring ke wilayah admin."""
    wilayah = sempitkan(user, company_code, [branch_code] if branch_code else None)
    pool = await get_core_pool()
    # `branch_codes` yang dikembalikan HARUS sudah diiris ke wilayah pemanggil.
    # Tanpa irisan ini, admin cabang LCL_01 tetap melihat bahwa seseorang juga
    # bertugas di LCL_CH_01 — barisnya tersaring, isinya bocor.
    baris = await pool.fetch(
        "SELECT u.id, u.username, u.role, u.is_active, ucr.role AS role_bisnis, "
        "       CASE WHEN $2::text[] IS NULL THEN ucr.branch_codes "
        "            ELSE ARRAY(SELECT b FROM unnest(ucr.branch_codes) b "
        "                       WHERE b = ANY($2)) END AS branch_codes "
        "FROM user_company_roles ucr JOIN users u ON u.id = ucr.user_id "
        "WHERE ucr.company_code = $1 AND ($2::text[] IS NULL OR ucr.branch_codes && $2) "
        "ORDER BY u.username", company_code, wilayah)
    return {"items": [dict(row) for row in baris], "wilayah": wilayah}


@router.get("/roles")
async def daftar_role(company_code: str, user=Depends(require_company_admin)):
    pastikan_wilayah(user, company_code)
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
        # Isolasi antar cabang: admin cabang hanya boleh menulis cabangnya.
        pastikan_cabang_tertulis(user, payload.company_code, [payload.branch_code])
        cabang = await pool.fetchval(
            "SELECT 1 FROM branches WHERE code = $1 AND company_code = $2 "
            "AND is_active = TRUE", payload.branch_code, payload.company_code)
        if not cabang:
            raise HTTPException(
                status_code=404,
                detail=f"Cabang '{payload.branch_code}' tidak ada di perusahaan ini.")
    elif wilayah_admin(user, payload.company_code) is not None:
        # Tanpa branch_code, penulisan berlaku untuk SEMUA cabang perusahaan —
        # termasuk cabang yang bukan wilayah admin cabang. Tolak.
        raise HTTPException(
            status_code=403,
            detail=("Admin cabang wajib memilih cabang. Perubahan tanpa cabang "
                    "berlaku untuk seluruh perusahaan."))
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


# ============================================================================
# Kelola pengguna dalam wilayah admin (keputusan pemilik 2026-11-16):
# admin perusahaan dan admin cabang boleh membuat, mengubah, dan menonaktifkan
# akun di wilayahnya. Hapus permanen tetap milik admin sistem, karena menghapus
# memutus jejak audit dan riwayat chat akun itu.
# ============================================================================

async def _role_boleh(pool, company_code: str, role: str) -> None:
    """Role yang boleh dipasang admin perusahaan: yang ada di perusahaannya."""
    if role == "admin":
        raise HTTPException(
            status_code=403,
            detail="Role Admin sistem hanya dapat diberikan admin sistem.")
    if role == "user":
        return
    roles = await svc.role_untuk_perusahaan(pool, company_code)
    if role not in {r["role"] for r in roles}:
        raise HTTPException(
            status_code=400,
            detail=f"Role '{role}' tidak dikelola perusahaan ini.")


async def _pengguna_dalam_wilayah(pool, company_code: str, user_id: int,
                                  wilayah: list[str] | None):
    """Pastikan target bisa DIUBAH oleh admin ini.

    Untuk admin cabang syaratnya himpunan bagian, bukan sekadar beririsan: akun
    yang juga bertugas di cabang lain tidak boleh diubah dari sini, karena role
    di `user_company_roles` berlaku untuk seluruh perusahaan — mengubahnya di
    sini berarti mengubah cabang lain juga.
    """
    baris = await pool.fetchrow(
        "SELECT u.id, u.username, u.is_active, ucr.branch_codes "
        "FROM users u JOIN user_company_roles ucr ON ucr.user_id = u.id "
        "WHERE u.id = $1 AND ucr.company_code = $2", user_id, company_code)
    if not baris:
        raise HTTPException(
            status_code=404,
            detail="Pengguna tidak punya akses di perusahaan ini.")
    if wilayah is not None:
        cabang = set(baris["branch_codes"] or [])
        if not cabang or not cabang <= set(wilayah):
            raise HTTPException(
                status_code=403,
                detail="Pengguna ini di luar wilayah wewenang admin.")
    return baris


_SQL_LINGKUP_AKUN = (
    "SELECT u.role = 'admin' AS admin_root, "
    "EXISTS (SELECT 1 FROM platform_admins pa WHERE pa.user_id = u.id AND pa.is_active) AS admin_platform, "
    "EXISTS (SELECT 1 FROM user_company_roles r WHERE r.user_id = u.id AND r.company_code <> $2) "
    "  AS peran_luar, "
    "EXISTS (SELECT 1 FROM company_admin_assignments ca WHERE ca.user_id = u.id "
    "        AND ca.company_code <> $2 AND ca.is_active) AS admin_luar "
    "FROM users u WHERE u.id = $1")


async def _pastikan_akun_hanya_di_perusahaan(pool, company_code: str, user_id: int) -> None:
    """Password, email, dan status aktif berlaku untuk seluruh akun, bukan per perusahaan.

    Admin perusahaan hanya boleh mengubahnya bila akun itu sepenuhnya milik perusahaannya. Akun yang juga
    bertugas di perusahaan lain, admin platform, atau admin root hanya boleh diubah admin platform; kalau
    tidak, admin perusahaan A bisa mengambil alih akun perusahaan B atau menaikkan diri ke admin platform.
    """
    baris = await pool.fetchrow(_SQL_LINGKUP_AKUN, user_id, company_code)
    if not baris:
        raise HTTPException(status_code=404, detail="Pengguna tidak ditemukan.")
    if any(baris[k] for k in ("admin_root", "admin_platform", "peran_luar", "admin_luar")):
        raise HTTPException(
            status_code=403,
            detail="Akun ini juga dipakai di luar perusahaan Anda atau berstatus admin platform. "
                   "Password, email, dan status hanya bisa diubah admin platform.")


@router.post("/pengguna", status_code=201)
async def buat_pengguna(payload: PenggunaBuat,
                        user=Depends(require_company_admin)):
    """Buat akun baru langsung dengan role perusahaan dan wilayah cabangnya."""
    wilayah = pastikan_wilayah(user, payload.company_code)
    pool = await get_core_pool()
    cabang = await validasi_cabang_perusahaan(
        pool, payload.company_code, payload.branch_codes)
    # Akun yang lahir di wilayah admin cabang harus tetap di wilayah itu.
    if wilayah is not None:
        luar = [k for k in cabang if k not in wilayah]
        if luar or not cabang:
            raise HTTPException(
                status_code=403,
                detail=("Akun baru harus ditempatkan di cabang yang Anda kelola: "
                        + ", ".join(wilayah)))
    await _role_boleh(pool, payload.company_code, payload.role)
    psvc.periksa_sandi(payload.password, wajib=True)

    from app.services.user_company_scope import (  # noqa: PLC0415
        replace_company_role_assignments,
    )
    async with pool.acquire() as conn:
        async with conn.transaction():
            # Akun di pintu perusahaan selalu bertipe `user`; role bisnisnya
            # hidup di user_company_roles, bukan di users.role.
            user_id = await psvc.sisipkan_pengguna(
                conn, username=payload.username, password=payload.password,
                email=payload.email, role="user", branch_codes=[])
            await replace_company_role_assignments(conn, pool, user_id, [{
                "company_code": payload.company_code,
                "role": payload.role,
                "branch_codes": cabang,
            }])
    await _audit(pool, user, "pengguna-create",
                 f"{payload.company_code}:{payload.username} "
                 f"role={payload.role} cabang={','.join(cabang) or 'semua'}")
    return {"user_id": user_id, "username": payload.username}


@router.put("/pengguna/{user_id}")
async def ubah_pengguna(user_id: int, payload: PenggunaUbah,
                        user=Depends(require_company_admin)):
    """Ubah email, password, role, atau wilayah cabang akun di perusahaannya."""
    wilayah = pastikan_wilayah(user, payload.company_code)
    pool = await get_core_pool()
    target = await _pengguna_dalam_wilayah(pool, payload.company_code,
                                           user_id, wilayah)
    if target["id"] == user.get("user_id"):
        raise HTTPException(status_code=400,
                            detail="Ubah akun Anda sendiri lewat menu akun.")
    if payload.password or payload.email is not None:
        await _pastikan_akun_hanya_di_perusahaan(pool, payload.company_code, user_id)

    cabang = None
    if payload.branch_codes is not None:
        cabang = await validasi_cabang_perusahaan(
            pool, payload.company_code, payload.branch_codes)
        if wilayah is not None:
            luar = [k for k in cabang if k not in wilayah]
            if luar or not cabang:
                raise HTTPException(
                    status_code=403,
                    detail=("Wilayah akun harus tetap di cabang yang Anda kelola: "
                            + ", ".join(wilayah)))
    if payload.role is not None:
        await _role_boleh(pool, payload.company_code, payload.role)
    psvc.periksa_sandi(payload.password, wajib=False)

    async with pool.acquire() as conn:
        async with conn.transaction():
            await psvc.perbarui_pengguna(
                conn, user_id, email=payload.email, password=payload.password)
            if payload.role is not None or cabang is not None:
                await conn.execute(
                    "UPDATE user_company_roles SET "
                    "role = COALESCE($3, role), "
                    "branch_codes = COALESCE($4::text[], branch_codes) "
                    "WHERE user_id = $1 AND company_code = $2",
                    user_id, payload.company_code, payload.role, cabang)
    await _audit(pool, user, "pengguna-update",
                 f"{payload.company_code}:{target['username']} "
                 f"role={payload.role or '-'} cabang={','.join(cabang) if cabang else '-'}")
    return {"user_id": user_id, "username": target["username"]}


@router.put("/pengguna/{user_id}/status")
async def status_pengguna(user_id: int, payload: PenggunaStatus,
                          user=Depends(require_company_admin)):
    """Aktifkan/nonaktifkan akun. Pengganti hapus permanen untuk admin perusahaan."""
    wilayah = pastikan_wilayah(user, payload.company_code)
    pool = await get_core_pool()
    target = await _pengguna_dalam_wilayah(pool, payload.company_code,
                                           user_id, wilayah)
    if target["id"] == user.get("user_id"):
        raise HTTPException(status_code=400,
                            detail="Anda tidak dapat menonaktifkan akun sendiri.")
    await _pastikan_akun_hanya_di_perusahaan(pool, payload.company_code, user_id)
    if not payload.is_active:
        # Jangan sampai admin perusahaan mengunci satu-satunya jalan masuk.
        sisa = await pool.fetchval(
            "SELECT count(*) FROM users u "
            "JOIN company_admin_assignments ca ON ca.user_id = u.id "
            "WHERE ca.company_code = $1 AND ca.is_active AND u.is_active "
            "AND u.id <> $2", payload.company_code, user_id)
        if sisa == 0:
            raise HTTPException(
                status_code=400,
                detail="Tidak dapat menonaktifkan: ini admin aktif terakhir "
                       "di perusahaan ini.")
    await psvc.set_status_pengguna(pool, user_id, payload.is_active)
    await _audit(pool, user,
                 "pengguna-aktif" if payload.is_active else "pengguna-nonaktif",
                 f"{payload.company_code}:{target['username']}")
    return {"user_id": user_id, "is_active": payload.is_active}

class GlosariumKirim(BaseModel):
    items: list[dict] = Field(default_factory=list)


async def _pastikan_perusahaan_ada(pool, company_code: str) -> None:
    """404 bila kodenya tidak dikenal; tanpa ini salah ketik tampak seperti kosong."""
    ada = await pool.fetchval(
        "SELECT 1 FROM companies WHERE code = $1 AND is_active", company_code)
    if not ada:
        raise HTTPException(status_code=404,
                            detail=f"Perusahaan '{company_code}' tidak ditemukan.")


@router.get("/glosarium")
async def lihat_glosarium(company_code: str,
                          user=Depends(require_company_admin)):
    """Glosarium yang berlaku untuk semua cabang perusahaan ini.

    Dibaca terpisah dari glosarium cabang supaya admin melihat lapisan mana yang
    ia ubah; urutan menang tetap global < perusahaan < cabang.
    """
    pastikan_wilayah(user, company_code)
    pool = await get_core_pool()
    await _pastikan_perusahaan_ada(pool, company_code)
    data = await muat_glosarium(pool, company_code)
    items = [{"istilah": istilah, "arti": arti} for istilah, arti in data.items()]
    return {"company_code": company_code, "items": items, "jumlah": len(items)}


@router.put("/glosarium")
async def simpan_glosarium_perusahaan(payload: GlosariumKirim,
                                      company_code: str,
                                      user=Depends(require_company_admin)):
    """Ganti seluruh glosarium perusahaan; validasinya sama dengan KB cabang."""
    pastikan_wilayah(user, company_code)
    bersih, errors = validasi_glosarium(payload.items)
    if errors:
        raise HTTPException(status_code=422, detail={
            "message": "Glosarium perusahaan tidak valid", "errors": errors})
    pool = await get_core_pool()
    await _pastikan_perusahaan_ada(pool, company_code)
    jumlah = await simpan_glosarium(pool, company_code, bersih,
                                    user.get("user_id"))
    await _audit(pool, user, "glosarium-perusahaan-save",
                 f"{company_code}:{jumlah} istilah")
    return {"company_code": company_code, "jumlah": jumlah, "items": bersih}
