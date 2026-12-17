import asyncio
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
import jwt
from datetime import datetime, timedelta, timezone
from collections import defaultdict, deque
import time
import logging
from app.core.config import settings
from app.core.database import get_core_pool
from app.core.security import (
    NAMA_COOKIE_SESI, _klaim_token_terverifikasi, oauth2_scheme, token_csrf, verify_password,
)
from app.services import akun_login_data  # SQL akun (review 4.3)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])

# --- Batas percobaan login GAGAL (anti brute-force), review 3.9 ---
# Tiga penghitung, semuanya hanya dihitung saat gagal:
# - username+IP: 5 per 60 detik (sukses login menghapusnya);
# - IP: 30 per 60 detik lintas username (credential stuffing dari satu IP);
# - username: 20 per 15 menit lintas IP (tebak password terdistribusi). Konsekuensi: penyerang bisa
#   menahan login satu akun paling lama 15 menit, sebagai ganti brute-force yang tak terbatas.
# Penghitung di Redis (dibagi antar worker); Redis tidak tersedia -> memori proses.
# IP dibaca lewat batas_laju.ip_klien (X-Forwarded-For hanya dari proxy tepercaya).
_LOGIN_MAX_ATTEMPTS = 5
_LOGIN_WINDOW_SECONDS = 60
_BATAS_LOGIN = (
    ("ui", _LOGIN_MAX_ATTEMPTS, _LOGIN_WINDOW_SECONDS),
    ("ip", 30, 60),
    ("u", 20, 900),
)
_login_attempts: dict[str, deque] = defaultdict(deque)


def _kunci_login(jenis: str, username: str, ip: str) -> str:
    return {"ui": f"{username}:{ip}", "ip": f"ip:{ip}", "u": f"u:{username}"}[jenis]


def _jumlah_memori(kunci: str, jendela: int, now: float) -> deque:
    antrean = _login_attempts[kunci]
    while antrean and now - antrean[0] > jendela:
        antrean.popleft()
    return antrean


async def _login_diblokir(username: str, ip: str) -> bool:
    from app.services import batas_laju
    if batas_laju.pakai_redis():
        try:
            for jenis, maks, jendela in _BATAS_LOGIN:
                if await batas_laju.jumlah("login:" + _kunci_login(jenis, username, ip), jendela) >= maks:
                    return True
            return False
        except batas_laju.RedisTidakTersedia as error:
            logger.warning("Batas login memakai memori proses, Redis tidak tersedia (%s)", error)
    now = time.monotonic()
    if len(_login_attempts) > 1024:
        for k in [k for k, v in _login_attempts.items() if not v or now - v[-1] > 900]:
            _login_attempts.pop(k, None)
    return any(len(_jumlah_memori(_kunci_login(j, username, ip), jendela, now)) >= maks
               for j, maks, jendela in _BATAS_LOGIN)


async def _catat_login_gagal(username: str, ip: str) -> None:
    from app.services import batas_laju
    if batas_laju.pakai_redis():
        try:
            for jenis, _maks, jendela in _BATAS_LOGIN:
                await batas_laju.tambah("login:" + _kunci_login(jenis, username, ip), jendela)
            return
        except batas_laju.RedisTidakTersedia as error:
            logger.warning("Batas login memakai memori proses, Redis tidak tersedia (%s)", error)
    now = time.monotonic()
    for jenis, _maks, jendela in _BATAS_LOGIN:
        _jumlah_memori(_kunci_login(jenis, username, ip), jendela, now).append(now)


async def _reset_login_berhasil(username: str, ip: str) -> None:
    from app.services import batas_laju
    if batas_laju.pakai_redis():
        try:
            await batas_laju.hapus("login:" + _kunci_login("ui", username, ip), _LOGIN_WINDOW_SECONDS)
            return
        except batas_laju.RedisTidakTersedia as error:
            logger.warning("Batas login memakai memori proses, Redis tidak tersedia (%s)", error)
    _login_attempts.pop(_kunci_login("ui", username, ip), None)


class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
    # Tetap dikirim untuk klien non-browser (skrip, harness). Frontend tidak menyimpannya: browser memakai
    # cookie HttpOnly yang dipasang respons yang sama (review 4.5).
    access_token: str
    token_type: str = "bearer"
    user_id: int
    username: str
    role: str
    allowed_branches: list[str]
    branch_roles: dict[str, str] = Field(default_factory=dict)
    # Admin dua tingkat (migrasi 033): dipakai frontend untuk memilih panel.
    is_root_admin: bool = False
    is_platform_admin: bool = False
    is_company_admin: bool = False
    companies: list[str] = Field(default_factory=list)
    # Wilayah admin perusahaan/cabang. Kosong = seluruh cabang `companies`.
    # Dipakai panel untuk membatasi pilihan cabang; server tetap memutuskan.
    admin_branches: list[str] = Field(default_factory=list)
    # Header X-CSRF-Token untuk permintaan yang mengubah data lewat cookie sesi.
    csrf_token: str | None = None


class MeResponse(BaseModel):
    """Keadaan akun yang dibaca ULANG dari DB, bukan dari token.

    Frontend menyimpan `user_data` di localStorage dan memakainya untuk memilih
    menu, jadi tanpa endpoint ini menu mengikuti keadaan saat login: setelah
    akses admin dicabut, menu panel tetap tampil sampai pengguna logout.
    Bentuknya sama dengan LoginResponse supaya frontend bisa menimpanya utuh.
    """
    user_id: int
    username: str
    role: str
    allowed_branches: list[str]
    branch_roles: dict[str, str] = Field(default_factory=dict)
    is_root_admin: bool = False
    is_platform_admin: bool = False
    is_company_admin: bool = False
    companies: list[str] = Field(default_factory=list)
    # Wilayah admin perusahaan/cabang. Kosong = seluruh cabang `companies`.
    # Dipakai panel untuk membatasi pilihan cabang; server tetap memutuskan.
    admin_branches: list[str] = Field(default_factory=list)
    # Diisi hanya bila sesi berasal dari cookie: frontend mendapatkannya lagi setelah halaman dimuat ulang.
    csrf_token: str | None = None


def _opsi_cookie() -> dict:
    from app.core.config import settings as s
    return {"httponly": True, "secure": s.auth_cookie_secure, "samesite": s.auth_cookie_samesite,
            "path": "/"}


def pasang_cookie_sesi(response: Response, token: str) -> None:
    response.set_cookie(NAMA_COOKIE_SESI, token, max_age=settings.access_token_expire_minutes * 60,
                        **_opsi_cookie())


# Aturan tingkat admin hidup di app/services/akses_admin.py supaya guard
# (require_company_admin) dan login membaca aturan yang sama.
from app.services.akses_admin import muat_akses_admin as _muat_akses_admin  # noqa: E402,F401


_HASH_TIRUAN: list[str] = []


def _hash_tiruan() -> str:
    """Hash bcrypt sekali pakai untuk menyamakan waktu login username tak dikenal."""
    if not _HASH_TIRUAN:
        from app.core.security import hash_password
        _HASH_TIRUAN.append(hash_password("tidak-dipakai-untuk-login"))
    return _HASH_TIRUAN[0]


@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest, request: Request, response: Response = None):
    # FastAPI selalu menyuntikkan Response lewat anotasinya; None hanya untuk pemanggilan langsung di tes unit.
    # --- Cek batas percobaan sebelum sentuh database ---
    from app.services.batas_laju import ip_klien
    client_ip = ip_klien(request)
    username_kunci = req.username.lower()
    if await _login_diblokir(username_kunci, client_ip):
        logger.warning("Batas percobaan login tercapai untuk %s dari %s", username_kunci, client_ip)
        raise HTTPException(
            status_code=429,
            detail=f"Terlalu banyak percobaan login. Coba lagi dalam {_LOGIN_WINDOW_SECONDS} detik."
        )

    try:
        pool = await get_core_pool()
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
        raise HTTPException(status_code=500, detail="Database connection error") from e

    user = await akun_login_data.ambil_akun_login(pool, req.username)
    # bcrypt selalu dijalankan (hash tiruan untuk username tak dikenal) dan status nonaktif baru disebut
    # setelah password benar: waktu respons dan pesan tidak membocorkan username mana yang terdaftar/aktif.
    # bcrypt memakan puluhan milidetik CPU: dijalankan di thread supaya event loop tetap melayani permintaan lain.
    password_benar = await asyncio.to_thread(
        verify_password, req.password, user["password_hash"] if user else _hash_tiruan())
    if not user or not password_benar:
        await _catat_login_gagal(username_kunci, client_ip)
        raise HTTPException(status_code=401, detail="Username atau password salah")

    if not user["is_active"]:
        await _catat_login_gagal(username_kunci, client_ip)
        raise HTTPException(status_code=403, detail="Akun Anda dinonaktifkan. Hubungi administrator.")

    # Login sukses -> reset hitungan gagal username+IP ini
    await _reset_login_berhasil(username_kunci, client_ip)

    from app.services.role_guard import (
        RolePermissionUnavailable, ambil_izin_role, bisnis_role_user,
        catat_gagal_scope_role,
    )
    role = user["role"]
    role_perms = None
    try:
        if bisnis_role_user({"role": role}):
            role_perms = await ambil_izin_role(pool, role)
    except RolePermissionUnavailable as error:
        await catat_gagal_scope_role(
            pool, role=role, reason_code=error.reason_code,
            user_id=user["id"], branch_code="GLOBAL",
            error_type=type(error.__cause__).__name__ if error.__cause__ else type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail="Izin role belum dapat diverifikasi. Login dihentikan dan admin diberi catatan.") from error

    try:
        if role_perms and role_perms["allowed_branches_mode"] == "all":
            allowed_branches = await akun_login_data.cabang_seluruh_perusahaan(pool, user["id"])
        else:
            allowed_branches = await akun_login_data.cabang_penugasan(pool, user["id"])
        from app.services.user_company_scope import (
            CompanyRoleScopeUnavailable, resolve_company_role_scope,
        )
        try:
            company_scope = await resolve_company_role_scope(pool, user["id"])
        except CompanyRoleScopeUnavailable as scope_error:
            await catat_gagal_scope_role(
                pool, role=role, reason_code=f"company_scope_{scope_error}",
                user_id=user["id"], branch_code="GLOBAL",
                error_type=type(scope_error.__cause__).__name__ if scope_error.__cause__ else type(scope_error).__name__)
            raise HTTPException(
                status_code=503,
                detail="Cakupan perusahaan belum dapat diverifikasi. Login dihentikan dan admin diberi catatan.") from scope_error
        if company_scope is not None:
            allowed_branches = company_scope["allowed_branches"]
            branch_roles = company_scope["branch_roles"]
        else:
            branch_roles = {}
    except HTTPException:
        raise
    except Exception as error:
        await catat_gagal_scope_role(
            pool, role=role, reason_code="branch_scope_read_failed",
            user_id=user["id"], branch_code="GLOBAL",
            error_type=type(error).__name__)
        raise HTTPException(
            status_code=503,
            detail="Cakupan cabang belum dapat diverifikasi. Login dihentikan dan admin diberi catatan.") from error

    payload = {
        "sub": str(user["id"]),
        "user_id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "allowed_branches": allowed_branches,
        "branch_roles": branch_roles,
        "tv": int(user.get("token_version") or 0),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)

    delegasi = await _muat_akses_admin(pool, user)
    if response is not None:
        pasang_cookie_sesi(response, token)

    return LoginResponse(
        access_token=token,
        user_id=user["id"],
        username=user["username"],
        role=user["role"],
        allowed_branches=allowed_branches,
        branch_roles=branch_roles,
        is_root_admin=delegasi["is_root_admin"],
        is_platform_admin=delegasi["is_platform_admin"],
        is_company_admin=delegasi["is_company_admin"],
        companies=delegasi["companies"],
        admin_branches=delegasi["admin_branches"],
        csrf_token=token_csrf(token),
    )


@router.post("/logout")
async def logout(response: Response):
    """Hapus cookie sesi browser. Publik: tanpa sesi sah pun cookie basi tetap perlu dibersihkan.

    Token yang sudah terbit tetap sah sampai kedaluwarsa bila disalin di luar browser; pencabutan semua sesi
    tetap lewat ganti password/nonaktifkan akun (token_version, review 1.15).
    """
    response.delete_cookie(NAMA_COOKIE_SESI, **_opsi_cookie())
    return {"message": "Anda telah logout."}


@router.get("/me", response_model=MeResponse)
async def me(request: Request, credentials: HTTPAuthorizationCredentials = Depends(oauth2_scheme)):
    """Keadaan akun sekarang, dibaca ulang dari DB.

    Dipakai frontend saat memuat panel supaya menu mengikuti hak yang berlaku
    hari ini, bukan hak saat login. Menolak (401) bila akun sudah nonaktif,
    sehingga sesi lama tidak terus menghidupkan panel admin.
    """
    payload, user_id = _klaim_token_terverifikasi(credentials)
    pool = await get_core_pool()
    user = await akun_login_data.ambil_akun_sesi(pool, user_id)
    if not user or not user["is_active"]:
        raise HTTPException(status_code=401, detail="Akun tidak aktif atau tidak ditemukan.")
    if int(payload.get("tv") or 0) != int(user.get("token_version") or 0):
        raise HTTPException(status_code=401, detail="Sesi sudah tidak berlaku. Silakan login ulang.")
    akses = await _muat_akses_admin(pool, user)
    return MeResponse(
        user_id=user["id"],
        username=user["username"],
        role=user["role"],
        allowed_branches=list(payload.get("allowed_branches") or []),
        branch_roles=payload.get("branch_roles") or {},
        csrf_token=(token_csrf(credentials.credentials)
                    if request.cookies.get(NAMA_COOKIE_SESI) == credentials.credentials else None),
        **akses,
    )
