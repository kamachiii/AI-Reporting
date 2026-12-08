"""K6: APP_ENV dan validasi konfigurasi saat startup per lingkungan."""
import secrets

import pytest
from cryptography.fernet import Fernet

from app.core.config import Settings, periksa_konfigurasi

pytestmark = pytest.mark.contract


def _cfg(app_env="production", **ubah):
    nilai = {
        "app_env": app_env,
        "secret_key": secrets.token_urlsafe(48),
        "fernet_key": Fernet.generate_key().decode(),
        "core_db_password": secrets.token_urlsafe(24),
        "redis_url": "redis://:rahasia-redis-panjang@redis:6379/0",
        "rate_limit_backend": "redis",
        "auth_cookie_secure": True,
        "security_headers_enabled": True,
        "hsts_enabled": True,
        "api_docs_enabled": False,
        "cors_origins": "",
    }
    nilai.update(ubah)
    return Settings(**nilai)


@pytest.mark.parametrize("env", ["development", "staging", "production"])
def test_konfigurasi_server_yang_benar_lolos(env):
    assert periksa_konfigurasi(_cfg(env)) == []


def test_app_env_tidak_dikenal_ditolak():
    galat = periksa_konfigurasi(_cfg("prod"))
    assert galat and "APP_ENV tidak dikenal" in galat[0]


def test_development_menerima_nilai_bawaan_lokal():
    cfg = _cfg("development", core_db_password="postgres", redis_url="redis://localhost:6379/0",
               rate_limit_backend="memory", auth_cookie_secure=False, hsts_enabled=False,
               api_docs_enabled=True, cors_origins="http://192.168.1.5:5173")
    assert periksa_konfigurasi(cfg) == []


@pytest.mark.parametrize("env", ["staging", "production"])
@pytest.mark.parametrize("ubah,kunci", [
    ({"auth_cookie_secure": False}, "AUTH_COOKIE_SECURE"),
    ({"core_db_password": "postgres"}, "CORE_DB_PASSWORD"),
    ({"core_db_password": "pendek"}, "CORE_DB_PASSWORD"),
    ({"rate_limit_backend": "memory"}, "RATE_LIMIT_BACKEND"),
    ({"redis_url": "redis://redis:6379/0"}, "REDIS_URL"),
    ({"security_headers_enabled": False}, "SECURITY_HEADERS_ENABLED"),
    ({"cors_origins": "https://dms.contoh.id,http://dms.contoh.id"}, "CORS_ORIGINS"),
])
def test_server_menolak_nilai_lokal(env, ubah, kunci):
    galat = periksa_konfigurasi(_cfg(env, **ubah))
    assert len(galat) == 1 and kunci in galat[0]


@pytest.mark.parametrize("ubah,kunci", [
    ({"api_docs_enabled": True}, "API_DOCS_ENABLED"),
    ({"hsts_enabled": False}, "SECURITY_HSTS_ENABLED"),
])
def test_aturan_khusus_production(ubah, kunci):
    galat = periksa_konfigurasi(_cfg("production", **ubah))
    assert len(galat) == 1 and kunci in galat[0]
    assert periksa_konfigurasi(_cfg("staging", **ubah)) == []


def test_fernet_tidak_valid_ditolak_di_semua_lingkungan():
    galat = periksa_konfigurasi(_cfg("development", fernet_key="bukan-kunci-fernet"))
    assert len(galat) == 1 and "FERNET_KEY tidak valid" in galat[0]


def test_secret_jwt_tetap_diperiksa():
    galat = periksa_konfigurasi(_cfg("development", secret_key="pendek"))
    assert any("JWT_SECRET_KEY" in g for g in galat)


def test_startup_gagal_cepat_dengan_pesan_lingkungan(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    env = {k: v for k, v in os.environ.items() if not k.startswith(("CORE_DB_", "REDIS_", "AUTH_COOKIE"))}
    env.update({"APP_ENV": "production", "JWT_SECRET_KEY": secrets.token_urlsafe(48),
                "FERNET_KEY": Fernet.generate_key().decode(), "CORE_DB_PASSWORD": "postgres"})
    backend = Path(__file__).resolve().parents[1]
    # load_dotenv tidak menimpa env yang sudah ada, jadi APP_ENV dan CORE_DB_PASSWORD di atas yang berlaku.
    hasil = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(backend)!r}); "
                            "import app.core.config"], cwd=tmp_path, env=env, capture_output=True,
                           text=True, timeout=60)
    assert hasil.returncode == 1
    assert "APP_ENV=production" in hasil.stdout and "CORE_DB_PASSWORD" in hasil.stdout


def test_csp_bawaan_server_tanpa_asal_localhost(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    backend = Path(__file__).resolve().parents[1]
    env = {k: v for k, v in os.environ.items() if not k.startswith("SECURITY_CSP")}
    kode = (f"import sys; sys.path.insert(0, {str(backend)!r}); from app.core.config import Settings; "
            "print(Settings.model_fields['content_security_policy'].default)")
    for app_env, ada in (("development", True), ("staging", False), ("production", False)):
        # Env lengkap dan valid untuk lingkungan server, supaya validasi startup saat impor lolos.
        env_uji = {**env, "APP_ENV": app_env, "JWT_SECRET_KEY": secrets.token_urlsafe(48),
                   "FERNET_KEY": Fernet.generate_key().decode(), "CORE_DB_PASSWORD": secrets.token_urlsafe(24),
                   "REDIS_URL": "redis://:rahasia-redis-panjang@redis:6379/0", "RATE_LIMIT_BACKEND": "redis",
                   "AUTH_COOKIE_SECURE": "true", "SECURITY_HSTS_ENABLED": "true", "API_DOCS_ENABLED": "false",
                   "CORS_ORIGINS": ""}
        hasil = subprocess.run([sys.executable, "-c", kode], cwd=tmp_path, env=env_uji, capture_output=True,
                               text=True, timeout=60)
        assert hasil.returncode == 0, hasil.stdout[-500:]
        assert ("localhost" in hasil.stdout) is ada, app_env
