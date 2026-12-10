import os
import sys
import logging
from pydantic_settings import BaseSettings
from dotenv import load_dotenv
from pydantic import Field
from urllib.parse import urlparse

from cryptography.fernet import Fernet

load_dotenv()

logger = logging.getLogger(__name__)


LINGKUNGAN = ("development", "staging", "production")
# Asal dev server (Vite, uvicorn lokal) hanya masuk CSP bawaan di development.
_CONNECT_LOKAL = (" http://127.0.0.1:8000 http://localhost:8000 ws://127.0.0.1:5173 ws://localhost:5173"
                  if os.getenv("APP_ENV", "development").strip().lower() == "development" else "")


class Settings(BaseSettings):
    # Lingkungan: development (bawaan, lokal), staging, production. Staging dan production menolak start bila
    # konfigurasi masih memakai nilai yang hanya aman di lokal (lihat periksa_konfigurasi).
    app_env: str = os.getenv("APP_ENV", "development").strip().lower()

    @property
    def lingkungan_server(self) -> bool:
        return self.app_env in ("staging", "production")

    # Database Core
    core_db_host: str = os.getenv("CORE_DB_HOST", "localhost")
    core_db_port: int = int(os.getenv("CORE_DB_PORT", "5433"))
    core_db_name: str = os.getenv("CORE_DB_NAME", "ai-dms")
    core_db_user: str = os.getenv("CORE_DB_USER", "postgres")
    core_db_password: str = os.getenv("CORE_DB_PASSWORD", "postgres")
    # Batas waktu (detik) koneksi core: sambung dan per perintah. Kueri core yang wajar selesai jauh di bawah ini.
    core_db_connect_timeout: float = float(os.getenv("CORE_DB_CONNECT_TIMEOUT", "10"))
    core_db_command_timeout: float = float(os.getenv("CORE_DB_COMMAND_TIMEOUT", "60"))

    # Redis
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # JWT
    secret_key: str = os.getenv("JWT_SECRET_KEY", "")
    algorithm: str = "HS256"
    access_token_expire_minutes: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))
    # Review 4.5: token sesi browser di cookie HttpOnly. Secure wajib true di HTTPS (production);
    # SameSite lax menahan cookie pada POST lintas situs, CSRF header menutup sisanya.
    auth_cookie_secure: bool = os.getenv(
        "AUTH_COOKIE_SECURE", "false").strip().lower() in ("1", "true", "yes", "on")
    auth_cookie_samesite: str = os.getenv("AUTH_COOKIE_SAMESITE", "lax").strip().lower()

    # Fernet (enkripsi password DB tenant & API Key AI)
    fernet_key: str = os.getenv("FERNET_KEY", "")

    # CORS (asal tambahan selain localhost/127.0.0.1, pisahkan dengan koma)
    cors_origins: str = os.getenv("CORS_ORIGINS", "")

    # Eksekusi Query Tenant (Gerbang #6)
    statement_timeout: str = os.getenv("STATEMENT_TIMEOUT", "10s")
    query_row_cap: int = int(os.getenv("QUERY_ROW_CAP", "500"))

    # Rate Limiting Chat User
    chat_rate_limit_max: int = int(os.getenv("CHAT_RATE_LIMIT_MAX", "10"))
    chat_rate_limit_window: int = int(os.getenv("CHAT_RATE_LIMIT_WINDOW", "60"))
    # Review 3.9: penghitung batas laju bersama di Redis ("redis") atau per proses ("memory").
    rate_limit_backend: str = os.getenv("RATE_LIMIT_BACKEND", "redis")
    # IP/CIDR reverse proxy yang boleh menentukan IP klien lewat X-Forwarded-For (pisahkan koma).
    trusted_proxy_ips: str = os.getenv("TRUSTED_PROXY_IPS", "")

    # Timeout Provider AI (detik)
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "60.0"))
    # Whole chat budget includes queue, KB, provider and all fanout tabs.
    # Max 600 seconds prevents indefinite work. SQL timeout is separate.
    chat_request_timeout_seconds: float = Field(
        default=float(os.getenv('CHAT_REQUEST_TIMEOUT_SECONDS','300')),ge=1,le=600)
    # Local diagnostic switch for answer semantics only. SQL access/security,
    # EXPLAIN, read-only execution and resource limits remain mandatory.
    vanna_answer_checks_enabled: bool = True
    # Enable after applying migration 019. Uses core DB, never SQL Memory replay.
    vanna_native_context_enabled: bool = False
    # Fase 4 katalog data: dataset/metrik disahkan masuk prompt (tabel fisik + syarat wajib) dan gerbang sumber.
    # Default nyala sejak 9 Des 2026: asap TST_01 setara katalog mati (#1059 vs #1060, kegagalan #84/#86 sudah
    # diperbaiki), biaya panggilan AI +2%, token +9%, median waktu +7%.
    katalog_runtime_enabled: bool = True
    # Tool `tanya_katalog` menyusun SQL satu tabel dari katalog. Nyala bawaan sejak tahap 3 (10 Des 2026): angka dari
    # dataset katalog wajib lewat tool ini; hanya berlaku bila katalog runtime juga nyala.
    # Lihat docs/RANCANGAN-JALUR-TERSTRUKTUR.md.
    katalog_tanya_enabled: bool = True
    # /docs, /redoc dan /openapi.json. Default tertutup supaya server production tidak membuka peta API.
    # Aktifkan di lokal lewat API_DOCS_ENABLED=true.
    api_docs_enabled: bool = False
    # Jawaban deterministik (skalar, satu baris, rincian bulanan, fanout) dihitung dari
    # baris SQL terverifikasi. Tanpa konteks native ia melewati panggilan AI kedua
    # (narasi). Pada konteks native ia selalu dilewati sejak commit c43a2cb (13 Okt),
    # sehingga tiap jawaban memakai dua panggilan AI. false = perilaku itu (bawaan).
    # true = konteks native ikut melewati panggilan kedua: lebih cepat dan tanpa token
    # keluaran narasi, tetapi kalimat jawaban lebih singkat. Lihat PROGRES 3fe.
    vanna_deterministic_bypass_native: bool = False
    # Narasi AI memakai instruksi singkat: hasil sudah tampil sebagai tabel/grafik, jadi
    # jangan membacakan ulang baris satu per satu. Hanya mengubah panjang kalimat, bukan data
    # atau pemeriksaan. false = instruksi lama (bawaan). Lihat PROGRES 3fh.
    vanna_narrative_brief: bool = False

    # Tenant Pool Manager (LRU Cache Pool DB Tenant)
    tenant_max_pools: int = int(os.getenv("TENANT_MAX_POOLS", "8"))
    tenant_pool_max_size: int = int(os.getenv("TENANT_POOL_MAX_SIZE", "10"))
    tenant_idle_timeout_seconds: float = float(os.getenv("TENANT_IDLE_TIMEOUT_SECONDS", "600.0"))

    # Vanna API (sumber KB global — opsional, sync gagal = KB global kosong)
    vanna_api_url: str = os.getenv("VANNA_API_URL", "")
    vanna_api_user: str = os.getenv("VANNA_API_USER", "")
    vanna_api_password: str = os.getenv("VANNA_API_PASSWORD", "")

    # Few-shot examples (jumlah contoh yang diinjeksi ke prompt LLM)
    fewshot_max_examples: int = int(os.getenv("FEWSHOT_MAX_EXAMPLES", "5"))

    # HIGH-1 — Visibilitas raw SQL di respons chat, DIPUTUSKAN DI SERVER
    # berdasarkan ROLE (bukan User-Agent). SQL = detail implementasi internal
    # (nama tabel/kolom produksi), jadi default-deny untuk role non-admin.
    # Format: daftar role dipisah koma. Contoh: "admin,admin_head".
    # Kosong = tidak ada role yang boleh melihat raw SQL (paling ketat).
    sql_visible_roles: str = os.getenv("SQL_VISIBLE_ROLES", "admin")

    # HIGH-2 — Security header HTTP (middleware app.main).
    # Aktif/nonaktif: matikan saat dev bila mengganggu (mis. debug toolbar).
    security_headers_enabled: bool = os.getenv(
        "SECURITY_HEADERS_ENABLED", "true").strip().lower() in ("1", "true", "yes", "on")
    # HSTS HANYA berguna di HTTPS. Di dev (HTTP) browser mengabaikannya, dan
    # mengirimnya bisa "menempel" di browser untuk localhost -> default mati.
    # Nyalakan eksplisit saat deployment HTTPS.
    hsts_enabled: bool = os.getenv(
        "SECURITY_HSTS_ENABLED", "false").strip().lower() in ("1", "true", "yes", "on")
    hsts_max_age: int = int(os.getenv("SECURITY_HSTS_MAX_AGE", "31536000"))
    # X-Frame-Options: DENY (default) atau SAMEORIGIN bila ada iframe internal.
    frame_options: str = os.getenv("SECURITY_FRAME_OPTIONS", "DENY").strip().upper()
    # CSP: default ketat. Vite dev butuh 'unsafe-inline' (style) + koneksi ws:
    # ke backend, jadi nilainya bisa dioverride lewat env per lingkungan.
    # "off" = jangan kirim header CSP sama sekali.
    content_security_policy: str = os.getenv("SECURITY_CSP", (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data:; "
        f"connect-src 'self'{_CONNECT_LOKAL}; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    ))
    # CSP KHUSUS halaman dokumentasi (/docs Swagger UI, /redoc, /openapi.json,
    # /docs/oauth2-redirect). Halaman ini memuat bundle dari cdn.jsdelivr.net,
    # font dari fonts.googleapis.com, dan inline <script>/<style> inisialisasi
    # — sehingga CSP global yang ketat membuat halaman BLANK.
    # CSP ini SENGAJA hanya berlaku untuk path dokumentasi; CSP global TIDAK
    # dilonggarkan. Isi "off" = jangan kirim CSP untuk path dokumentasi.
    content_security_policy_docs: str = os.getenv("SECURITY_CSP_DOCS", (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net "
        "https://fonts.googleapis.com; "
        "img-src 'self' data: https://fastapi.tiangolo.com https://cdn.jsdelivr.net; "
        "font-src 'self' data: https://fonts.gstatic.com https://cdn.jsdelivr.net; "
        "connect-src 'self'; "
        "object-src 'none'; "
        "base-uri 'self'; "
        "frame-ancestors 'none'; "
        "form-action 'self'"
    ))
    referrer_policy: str = os.getenv(
        "SECURITY_REFERRER_POLICY", "strict-origin-when-cross-origin")



settings = Settings()

# --- Validasi startup (fail-fast) ---
# Tanpa ini, JWT bisa dipalsukan dengan secret default dan Fernet crash saat import.
# Penanda nilai contoh di repo (.env.example, Readme). Nilai contoh panjangnya lolos batas 32 karakter, jadi
# panjang saja tidak cukup: siapa pun yang membaca repo bisa memalsukan JWT admin bila nilai contoh terpakai.
_PENANDA_PLACEHOLDER_JWT = ("change_me", "isi_dengan", "super_secure", "placeholder", "contoh", "example",
                            "your_", "ganti_", "di_sini", "secret_key")


def periksa_secret_jwt(nilai: str | None) -> list[str]:
    """Galat konfigurasi untuk JWT_SECRET_KEY; kosong berarti layak dipakai."""
    nilai = nilai or ""
    if not nilai:
        return ["JWT_SECRET_KEY belum diisi. Isi minimal 32 karakter acak di backend/.env"]
    galat = []
    if any(p in nilai.lower() for p in _PENANDA_PLACEHOLDER_JWT):
        galat.append("JWT_SECRET_KEY masih memakai nilai contoh/placeholder. Buat dengan: "
                     "python -c \"import secrets; print(secrets.token_urlsafe(48))\"")
    if len(nilai) < 32:
        galat.append("JWT_SECRET_KEY terlalu pendek (minimal 32 karakter).")
    elif len(set(nilai)) < 12:
        galat.append("JWT_SECRET_KEY terlalu mudah ditebak (variasi karakter terlalu sedikit).")
    return galat


_PASSWORD_DB_LEMAH = ("", "postgres", "password", "admin", "root", "123456")


def _galat_lingkungan(cfg: Settings) -> list[str]:
    """Aturan tambahan staging/production: nilai bawaan lokal tidak boleh ikut ke server."""
    if cfg.app_env not in LINGKUNGAN:
        return [f"APP_ENV tidak dikenal: {cfg.app_env!r}. Pilih salah satu: {', '.join(LINGKUNGAN)}."]
    if not cfg.lingkungan_server:
        return []
    env = cfg.app_env
    galat = []
    if not cfg.auth_cookie_secure:
        galat.append(f"AUTH_COOKIE_SECURE wajib true di {env} (cookie sesi hanya lewat HTTPS).")
    if cfg.core_db_password.lower() in _PASSWORD_DB_LEMAH or len(cfg.core_db_password) < 12:
        galat.append(f"CORE_DB_PASSWORD di {env} wajib diisi minimal 12 karakter dan bukan nilai bawaan.")
    if cfg.rate_limit_backend != "redis":
        galat.append(f"RATE_LIMIT_BACKEND wajib redis di {env} (batas memori tidak dibagi antar-worker).")
    if not urlparse(cfg.redis_url).password:
        galat.append(f"REDIS_URL di {env} wajib memakai password (redis://:<password>@host:6379/0).")
    if not cfg.security_headers_enabled:
        galat.append(f"SECURITY_HEADERS_ENABLED tidak boleh dimatikan di {env}.")
    asal_http = [o.strip() for o in cfg.cors_origins.split(",") if o.strip().startswith("http://")]
    if asal_http:
        galat.append(f"CORS_ORIGINS di {env} hanya boleh https://: {', '.join(asal_http)}")
    if env == "production":
        if cfg.api_docs_enabled:
            galat.append("API_DOCS_ENABLED harus false di production.")
        if not cfg.hsts_enabled:
            galat.append("SECURITY_HSTS_ENABLED wajib true di production.")
    return galat


def periksa_konfigurasi(cfg: Settings) -> list[str]:
    """Semua galat konfigurasi startup; kosong berarti backend boleh jalan."""
    galat = periksa_secret_jwt(cfg.secret_key)
    if not cfg.fernet_key:
        galat.append(
            "FERNET_KEY belum diisi. Generate dengan: "
            "python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    else:
        try:
            Fernet(cfg.fernet_key.encode())
        except ValueError as e:
            galat.append(f"FERNET_KEY tidak valid: {e}")
    return galat + _galat_lingkungan(cfg)


_errors = periksa_konfigurasi(settings)
if _errors:
    for err in _errors:
        logger.critical(f"FATAL CONFIG: {err}")
    print("=" * 60)
    print(f"FATAL: Konfigurasi backend tidak valid (APP_ENV={settings.app_env}):")
    for err in _errors:
        print(f"  - {err}")
    print("=" * 60)
    sys.exit(1)
