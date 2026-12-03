import hashlib
import hmac

from cryptography.fernet import Fernet
import bcrypt
import jwt
from jwt import ExpiredSignatureError
from jwt import InvalidTokenError as JWTError
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.security.utils import get_authorization_scheme_param
from app.core.config import settings

# Inisialisasi Fernet Cipher
fernet_cipher = Fernet(settings.fernet_key.encode())

def encrypt_credential(plain_text: str) -> str:
    return fernet_cipher.encrypt(plain_text.encode()).decode()

def decrypt_credential(encrypted_text: str) -> str:
    return fernet_cipher.decrypt(encrypted_text.encode()).decode()

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    try:
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except (ValueError, TypeError):
        return False

# Review 4.5 (CR-M18): browser memegang token sesi di cookie HttpOnly, bukan localStorage, jadi skrip di
# halaman (XSS) tidak bisa membacanya. Cookie terkirim otomatis, maka setiap permintaan yang mengubah data
# lewat cookie wajib membawa header CSRF. Nilainya HMAC dari token sesi: tidak bisa dibuat tanpa secret,
# tidak bisa ditimpa lewat cookie dari subdomain lain, dan hanya diterima frontend lewat respons
# login / `/auth/me` yang dilindungi CORS. Header Bearer tetap diterima untuk klien non-browser (skrip,
# tes, harness); browser tidak pernah mengirimnya otomatis sehingga tidak membuka celah CSRF.
NAMA_COOKIE_SESI = "dms_sesi"
HEADER_CSRF = "X-CSRF-Token"
_METODE_AMAN = frozenset({"GET", "HEAD", "OPTIONS"})


def token_csrf(token_sesi: str) -> str:
    return hmac.new(settings.secret_key.encode(), b"csrf:" + token_sesi.encode(),
                    hashlib.sha256).hexdigest()


def periksa_csrf(request: Request, token_sesi: str) -> None:
    kiriman = request.headers.get(HEADER_CSRF) or ""
    if not kiriman or not hmac.compare_digest(kiriman, token_csrf(token_sesi)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Token CSRF tidak valid. Muat ulang halaman lalu coba lagi.")


class _KredensialSesi(HTTPBearer):
    """Bearer header lebih dulu; tanpa itu cookie sesi, dengan CSRF untuk metode yang mengubah data.

    Turunan HTTPBearer supaya skema keamanan OpenAPI dan pengenal dependency tetap sama.
    FastAPI >=0.1xx mengubah HTTPBearer: kredensial tidak ada → 401. Kontrak aplikasi ini (seluruh tes +
    frontend) memakai 403 untuk permintaan tanpa token, jadi None dikembalikan dan guard menaikkan 403.
    """

    async def __call__(self, request: Request) -> HTTPAuthorizationCredentials | None:
        skema, nilai = get_authorization_scheme_param(request.headers.get("Authorization"))
        if skema.lower() == "bearer" and nilai:
            return HTTPAuthorizationCredentials(scheme="Bearer", credentials=nilai)
        token = request.cookies.get(NAMA_COOKIE_SESI)
        if not token:
            return None
        if request.method not in _METODE_AMAN:
            periksa_csrf(request, token)
        return HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)


oauth2_scheme = _KredensialSesi(auto_error=False)


def _tolak_tanpa_kredensial(credentials: HTTPAuthorizationCredentials | None) -> None:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak: Token tidak ditemukan.",
        )


def _tolak_versi_token_basi(payload: dict, row) -> None:
    """401 bila klaim tv token tidak sama dengan users.token_version (migrasi 047).

    Versi naik saat password diganti atau akun dinonaktifkan, jadi token lama mati seketika.
    Token tanpa tv (terbit sebelum migrasi) dianggap versi 0.
    """
    if row is None:
        return
    if int(payload.get("tv") or 0) != int(row.get("token_version") or 0):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Sesi sudah tidak berlaku. Silakan login ulang.")


def require_roles(*roles):
    """Factory guard generik (Fase C RBAC, Revisi v3): JWT -> verifikasi
    ulang ke DB (role + is_active segar, bukan klaim token basi) -> role
    harus anggota yang diizinkan.

    Klaim "role" payload disegarkan dari DB agar demosi/promosi berlaku
    seketika tanpa menunggu token 24 jam kedaluwarsa.
    """
    diizinkan = frozenset(roles)

    async def _guard(credentials: HTTPAuthorizationCredentials | None = Depends(oauth2_scheme)):
        _tolak_tanpa_kredensial(credentials)
        token = credentials.credentials
        try:
            payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        except ExpiredSignatureError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token sudah kadaluarsa. Silakan login ulang."
            )
        except JWTError:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token tidak valid. Silakan login ulang."
            )
        user_id = payload.get("user_id")
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token tidak valid.")
        try:
            from app.core.database import get_core_pool
            pool = await get_core_pool()
            row = await pool.fetchrow("SELECT role, is_active, username, token_version FROM users WHERE id = $1", user_id)
        except Exception:
            raise HTTPException(status_code=503, detail="Layanan verifikasi sedang tidak tersedia.")
        _tolak_versi_token_basi(payload, row)
        role_allowed = bool(row and row["role"] in diizinkan)
        if (row and not role_allowed and diizinkan == frozenset(_CHAT_ROLES)
                and row["role"] not in {"admin", "user"}):
            try:
                registered = await pool.fetchval(
                    "SELECT 1 FROM role_registry WHERE role = $1 AND is_active = TRUE",
                    row["role"])
                role_allowed = bool(registered)
            except Exception:
                raise HTTPException(status_code=503,
                                    detail="Layanan verifikasi role sedang tidak tersedia.")
        if not row or not row["is_active"] or not role_allowed:
            pesan = "Akses ditolak: role Anda tidak diizinkan untuk fitur ini."
            if (row and row["is_active"] and row["role"] == "admin"
                    and diizinkan == frozenset(_CHAT_ROLES)):
                pesan = ("Akun admin tidak memiliki akses chat karena admin adalah "
                         "pengatur sistem tanpa cabang. Gunakan akun dengan company "
                         "role pada cabang terkait, atau minta administrator "
                         "menugaskan role tersebut kepada akun Anda.")
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=pesan
            )
        from app.services.role_guard import (
            RolePermissionUnavailable, ambil_izin_role, bisnis_role_user,
            catat_gagal_scope_role,
        )
        role = row["role"]
        role_perms = None
        try:
            if bisnis_role_user({"role": role}):
                role_perms = await ambil_izin_role(pool, role)
        except RolePermissionUnavailable as error:
            await catat_gagal_scope_role(
                pool, role=role, reason_code=error.reason_code,
                user_id=user_id, branch_code="GLOBAL",
                error_type=type(error.__cause__).__name__ if error.__cause__ else type(error).__name__)
            raise HTTPException(
                status_code=503,
                detail="Izin role belum dapat diverifikasi. Permintaan dihentikan dan admin diberi catatan.")

        allowed_branches = []
        try:
            if role_perms and role_perms["allowed_branches_mode"] == "all":
                rows = await pool.fetch(
                    "SELECT DISTINCT target.code FROM user_branches ub "
                    "JOIN branches anchor ON anchor.code = ub.branches_code "
                    "JOIN companies c ON c.code = anchor.company_code "
                    "JOIN branches target ON target.company_code = c.code "
                    "JOIN companies target_company ON target_company.code = target.company_code "
                    "WHERE ub.user_id = $1 AND anchor.is_active = true "
                    "AND c.is_active = true AND target.is_active = true "
                    "AND target_company.is_active = true", user_id)
            else:
                rows = await pool.fetch("""
                    SELECT b.code FROM user_branches ub
                    JOIN branches b ON ub.branches_code = b.code
                    JOIN companies c ON c.code = b.company_code
                    WHERE ub.user_id = $1 AND b.is_active = true
                      AND c.is_active = true
                """, user_id)
            allowed_branches = [r["code"] for r in rows]
            from app.services.user_company_scope import (
                CompanyRoleScopeUnavailable, resolve_company_role_scope,
            )
            try:
                company_scope = await resolve_company_role_scope(pool, user_id)
            except CompanyRoleScopeUnavailable as scope_error:
                await catat_gagal_scope_role(
                    pool, role=role, reason_code=f"company_scope_{scope_error}",
                    user_id=user_id, branch_code="GLOBAL",
                    error_type=type(scope_error.__cause__).__name__ if scope_error.__cause__ else type(scope_error).__name__)
                raise HTTPException(
                    status_code=503,
                    detail="Cakupan perusahaan belum dapat diverifikasi. Permintaan dihentikan dan admin diberi catatan.")
            if company_scope is not None:
                allowed_branches = company_scope["allowed_branches"]
        except HTTPException:
            raise
        except Exception as error:
            await catat_gagal_scope_role(
                pool, role=role, reason_code="branch_scope_read_failed",
                user_id=user_id, branch_code="GLOBAL",
                error_type=type(error).__name__)
            raise HTTPException(
                status_code=503,
                detail="Cakupan cabang belum dapat diverifikasi. Permintaan dihentikan dan admin diberi catatan.")

        segar = dict(payload)
        segar["role"] = row["role"]
        # Username disegarkan dari DB: token lama bisa saja tidak memuatnya,
        # dan chat membutuhkannya untuk memilih konfigurasi AI per cabang.
        username = row.get("username") if hasattr(row, "get") else None
        if username:
            segar["username"] = username
        segar["allowed_branches"] = allowed_branches
        if company_scope is not None:
            segar["branch_roles"] = company_scope["branch_roles"]
            segar["company_codes"] = company_scope["company_codes"]
        return segar

    return _guard

async def require_admin_role(credentials: HTTPAuthorizationCredentials | None = Depends(oauth2_scheme)):
    _tolak_tanpa_kredensial(credentials)
    token = credentials.credentials
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except ExpiredSignatureError:
        # Token sudah kadaluarsa
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token sudah kadaluarsa. Silakan login ulang."
        )
    except JWTError:
        # Token tidak valid atau format salah
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token tidak valid. Silakan login ulang."
        )

    # Validasi user masih ada di DB dan role-nya masih admin.
    # Tanpa ini, token lama tetap berlaku 24 jam setelah user dihapus/di-demote.
    user_id = payload.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token tidak valid.")
    try:
        from app.core.database import get_core_pool
        pool = await get_core_pool()
        row = await pool.fetchrow("SELECT role, is_active, token_version FROM users WHERE id = $1", user_id)
    except Exception:
        # DB bermasalah: jangan biarkan request lewat hanya berdasarkan klaim token
        raise HTTPException(status_code=503, detail="Layanan verifikasi sedang tidak tersedia.")
    _tolak_versi_token_basi(payload, row)
    if not row or not row["is_active"] or row["role"] != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak: Memerlukan role 'admin'."
        )
    return payload


# ---------------------------------------------------------------------------
# Admin dua tingkat (migrasi 033): admin sistem/platform + admin perusahaan.
# Bentuk tabel mengikuti sistem PKL (platform_admins &
# company_admin_assignments) supaya database hasil restore tetap kompatibel.
# ---------------------------------------------------------------------------
def _klaim_token_terverifikasi(
        credentials: HTTPAuthorizationCredentials | None) -> tuple[dict, int]:
    """Decode JWT + kembalikan (payload, user_id); 401 bila tidak valid."""
    _tolak_tanpa_kredensial(credentials)
    try:
        payload = jwt.decode(credentials.credentials, settings.secret_key,
                             algorithms=[settings.algorithm])
    except ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Token sudah kadaluarsa. Silakan login ulang.")
    except JWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Token tidak valid. Silakan login ulang.")
    user_id = payload.get("user_id")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Token tidak valid.")
    return payload, user_id


_SQL_DELEGASI_ADMIN = (
    "SELECT u.role, u.is_active, "
    "       (pa.user_id IS NOT NULL) AS platform_admin, "
    "       (SELECT array_agg(ca.company_code ORDER BY ca.company_code) "
    "        FROM company_admin_assignments ca "
    "        WHERE ca.user_id = u.id AND ca.is_active = TRUE) AS companies "
    "FROM users u LEFT JOIN platform_admins pa "
    "  ON pa.user_id = u.id AND pa.is_active = TRUE "
    "WHERE u.id = $1")


async def _muat_delegasi_admin(user_id: int) -> dict | None:
    from app.core.database import get_core_pool
    try:
        pool = await get_core_pool()
        return await pool.fetchrow(_SQL_DELEGASI_ADMIN, user_id)
    except Exception:
        raise HTTPException(status_code=503,
                            detail="Layanan verifikasi sedang tidak tersedia.")


async def require_platform_admin(credentials: HTTPAuthorizationCredentials | None = Depends(oauth2_scheme)):
    """Admin sistem: role 'admin' (root) ATAU delegasi platform_admins.

    Mengembalikan payload JWT yang disegarkan dari DB: role segar,
    `is_root_admin` (khusus akun admin), `is_platform_admin`, `companies`,
    dan `admin_branches`.

    Akun yang juga ditugaskan sebagai admin perusahaan TIDAK lolos di sini:
    satu akun hanya memegang satu tingkat (keputusan pemilik 2026-11-16).
    """
    from app.services.akses_admin import muat_akses_admin  # noqa: PLC0415

    payload, user_id = _klaim_token_terverifikasi(credentials)
    from app.core.database import get_core_pool  # noqa: PLC0415
    try:
        pool = await get_core_pool()
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Layanan verifikasi sedang tidak tersedia.")
    row = await pool.fetchrow(
        "SELECT id, username, role, is_active, token_version FROM users WHERE id = $1", user_id)
    _tolak_versi_token_basi(payload, row)
    if not row or not row["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun tidak aktif atau tidak ditemukan.")
    akses = await muat_akses_admin(pool, row)
    if not akses["is_platform_admin"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak: memerlukan admin sistem (platform).")
    segar = dict(payload)
    segar.update({
        "role": row["role"],
        "is_root_admin": akses["is_root_admin"],
        "is_platform_admin": True,
        "is_company_admin": akses["is_company_admin"],
        "companies": akses["companies"],
        "admin_branches": akses["admin_branches"],
    })
    return segar


async def require_company_admin(credentials: HTTPAuthorizationCredentials | None = Depends(oauth2_scheme)):
    """Admin perusahaan / admin cabang: delegasi `company_admin_assignments` aktif.

    Platform admin (root/delegasi) juga lolos untuk pengawasan; bagi mereka
    `companies` bernilai None yang berarti "semua perusahaan aktif".

    Wilayah dibaca lewat `muat_akses_admin` — fungsi yang sama dengan
    `/auth/login` dan `/auth/me`. Kalau guard ini punya salinannya sendiri,
    salinan itulah yang akan menyimpang dan membocorkan wewenang.
    """
    from app.services.akses_admin import muat_akses_admin  # noqa: PLC0415

    payload, user_id = _klaim_token_terverifikasi(credentials)
    from app.core.database import get_core_pool  # noqa: PLC0415
    try:
        pool = await get_core_pool()
    except Exception:
        raise HTTPException(
            status_code=503,
            detail="Layanan verifikasi sedang tidak tersedia.")
    row = await pool.fetchrow(
        "SELECT id, username, role, is_active, token_version FROM users WHERE id = $1", user_id)
    _tolak_versi_token_basi(payload, row)
    if not row or not row["is_active"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akun tidak aktif atau tidak ditemukan.")
    akses = await muat_akses_admin(pool, row)
    if not (akses["is_platform_admin"] or akses["is_company_admin"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak: memerlukan admin perusahaan.")
    segar = dict(payload)
    segar.update({
        "role": row["role"],
        "is_root_admin": akses["is_root_admin"],
        "is_platform_admin": akses["is_platform_admin"],
        "is_company_admin": akses["is_company_admin"],
        # None = semua perusahaan (admin sistem); daftar = milik admin ini.
        "companies": None if akses["is_platform_admin"] else akses["companies"],
        "admin_branches": akses["admin_branches"],
    })
    return segar


# Guard chat (Fase C): user legacy + 7 role bisnis BOLEH chat; admin tetap
# TIDAK punya akses chat (keputusan domain 2026-08-31: admin = pengatur
# sistem, tanpa cabang). Dibangun di atas factory generik — pola
# Depends(require_user_role) di seluruh router tetap jalan tanpa ubahan.
from app.services.role_guard import CHAT_ROLES as _CHAT_ROLES

require_user_role = require_roles(*_CHAT_ROLES)