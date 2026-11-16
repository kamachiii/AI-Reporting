from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
import jwt
from datetime import datetime, timedelta, timezone
from collections import defaultdict, deque
import time
import logging
from app.core.config import settings
from app.core.database import get_core_pool
from app.core.security import _klaim_token_terverifikasi, oauth2_scheme, verify_password

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["Authentication"])

# --- Rate limiting sederhana (anti brute-force) ---
# Maksimal 5 percobaan GAGAL per kombinasi username+IP dalam 60 detik.
# Sukses login menghapus hitungan. In-memory: cukup untuk single-instance dev/PKL.
_LOGIN_MAX_ATTEMPTS = 5
_LOGIN_WINDOW_SECONDS = 60
_login_attempts: dict[str, deque] = defaultdict(deque)


class LoginRequest(BaseModel):
    username: str
    password: str

class LoginResponse(BaseModel):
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


async def _muat_akses_admin(pool, user_row) -> dict:
    """Hitung tingkat admin dari DB dengan satu aturan yang berlaku di semua jalur.

    Tingkatan yang mengikat (keputusan pemilik):
    - admin sistem: `users.role = 'admin'` atau baris aktif `platform_admins`
    - admin perusahaan: baris aktif `company_admin_assignments`
    - admin cabang: TIDAK punya panel sendiri. `user_company_roles.branch_codes`
      adalah cakupan DATA untuk chat, bukan hak atas panel admin.

    Akun yang ditugaskan sebagai admin perusahaan diperlakukan sebagai admin
    PERUSAHAAN saja, bukan admin sistem. Tanpa aturan ini satu akun bisa memegang
    dua tingkat sekaligus, dan tingkat tertinggi selalu menang — persis yang
    membuat admin perusahaan melihat seluruh menu admin sistem.
    Akun `role = 'admin'` tetap admin sistem meski juga ditugaskan di perusahaan,
    karena dialah yang mengangkat admin perusahaan.
    """
    baris = await pool.fetchrow(
        "SELECT (SELECT 1 FROM platform_admins "
        "        WHERE user_id = $1 AND is_active) AS platform, "
        "       (SELECT array_agg(company_code ORDER BY company_code) "
        "        FROM company_admin_assignments "
        "        WHERE user_id = $1 AND is_active) AS companies", user_row["id"])
    is_root = user_row["role"] == "admin"
    companies = list((baris or {}).get("companies") or [])
    is_company = bool(companies)
    is_platform = is_root or (bool((baris or {}).get("platform")) and not is_company)
    return {
        "is_root_admin": is_root,
        "is_platform_admin": is_platform,
        "is_company_admin": is_company,
        # Admin sistem mengawasi semua perusahaan; admin perusahaan hanya miliknya.
        "companies": companies if is_company else [],
    }

@router.post("/login", response_model=LoginResponse)
async def login(req: LoginRequest, request: Request):
    # --- Cek rate limit sebelum sentuh database ---
    client_ip = request.client.host if request.client else "unknown"
    attempt_key = f"{req.username.lower()}:{client_ip}"
    now = time.monotonic()

    # Evict berkala: buang key kadaluarsa & key kosong agar dict tidak tumbuh
    # tanpa batas (username yang tak pernah login sukses tak pernah ter-reset).
    if len(_login_attempts) > 1024:
        for k in [k for k, v in _login_attempts.items()
                  if not v or now - v[-1] > _LOGIN_WINDOW_SECONDS]:
            _login_attempts.pop(k, None)

    attempts = _login_attempts[attempt_key]
    while attempts and now - attempts[0] > _LOGIN_WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= _LOGIN_MAX_ATTEMPTS:
        logger.warning(f"Rate limit triggered for {attempt_key}")
        raise HTTPException(
            status_code=429,
            detail=f"Terlalu banyak percobaan login. Coba lagi dalam {_LOGIN_WINDOW_SECONDS} detik."
        )

    try:
        pool = await get_core_pool()
    except Exception as e:
        logger.error(f"Database connection failed: {e}")
        raise HTTPException(status_code=500, detail="Database connection error")

    user = await pool.fetchrow(
        "SELECT id, username, password_hash, role, is_active FROM users WHERE username = $1",
        req.username
    )
    if not user:
        attempts.append(now)
        raise HTTPException(status_code=401, detail="Username atau password salah")

    if not user["is_active"]:
        # Akun dinonaktifkan admin — pesan spesifik agar tidak membingungkan
        attempts.append(now)
        raise HTTPException(status_code=403, detail="Akun Anda dinonaktifkan. Hubungi administrator.")

    if not verify_password(req.password, user["password_hash"]):
        attempts.append(now)
        raise HTTPException(status_code=401, detail="Username atau password salah")

    # Login sukses -> reset hitungan gagal untuk user ini
    attempts.clear()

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
            detail="Izin role belum dapat diverifikasi. Login dihentikan dan admin diberi catatan.")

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
                "AND target_company.is_active = true", user["id"])
        else:
            rows = await pool.fetch("""
                SELECT b.code FROM user_branches ub
                JOIN branches b ON ub.branches_code = b.code
                JOIN companies c ON c.code = b.company_code
                WHERE ub.user_id = $1 AND b.is_active = true
                  AND c.is_active = true
            """, user["id"])
        allowed_branches = [row["code"] for row in rows]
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
                detail="Cakupan perusahaan belum dapat diverifikasi. Login dihentikan dan admin diberi catatan.")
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
            detail="Cakupan cabang belum dapat diverifikasi. Login dihentikan dan admin diberi catatan.")

    payload = {
        "sub": str(user["id"]),
        "user_id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "allowed_branches": allowed_branches,
        "branch_roles": branch_roles,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)

    delegasi = await _muat_akses_admin(pool, user)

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
    )


@router.get("/me", response_model=MeResponse)
async def me(credentials: HTTPAuthorizationCredentials = Depends(oauth2_scheme)):
    """Keadaan akun sekarang, dibaca ulang dari DB.

    Dipakai frontend saat memuat panel supaya menu mengikuti hak yang berlaku
    hari ini, bukan hak saat login. Menolak (401) bila akun sudah nonaktif,
    sehingga sesi lama tidak terus menghidupkan panel admin.
    """
    payload, user_id = _klaim_token_terverifikasi(credentials)
    pool = await get_core_pool()
    user = await pool.fetchrow(
        "SELECT id, username, role, is_active FROM users WHERE id = $1", user_id)
    if not user or not user["is_active"]:
        raise HTTPException(status_code=401, detail="Akun tidak aktif atau tidak ditemukan.")
    akses = await _muat_akses_admin(pool, user)
    return MeResponse(
        user_id=user["id"],
        username=user["username"],
        role=user["role"],
        allowed_branches=list(payload.get("allowed_branches") or []),
        branch_roles=payload.get("branch_roles") or {},
        **akses,
    )
