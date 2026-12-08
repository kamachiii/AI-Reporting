"""K6: Dockerfile, compose server, dan contoh env tetap selaras dengan kode."""
import re
from pathlib import Path

import pytest

from app.core.config import Settings

pytestmark = pytest.mark.contract

AKAR = Path(__file__).resolve().parents[2]
DEPLOY = AKAR / "deploy"
# Variabel compose yang bukan field Settings (interpolasi compose, image, atau init_db.py).
_VARIABEL_COMPOSE = {"DMS_TAG", "DMS_HTTP_PORT", "DMS_SUBNET", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD",
                     "REDIS_PASSWORD", "BOOTSTRAP_ADMIN_PASSWORD", "BOOTSTRAP_USER_PASSWORD", "UVICORN_WORKERS",
                     "BACKEND_MEMORY_LIMIT"}
# Nama env yang dibaca Settings tetapi berbeda dari nama field.
_ALIAS_ENV = {"JWT_SECRET_KEY": "secret_key", "SECURITY_HEADERS_ENABLED": "security_headers_enabled",
              "SECURITY_HSTS_ENABLED": "hsts_enabled"}


def _kunci_env(berkas: Path) -> list[str]:
    return re.findall(r"^([A-Z][A-Z0-9_]*)=", berkas.read_text(encoding="utf-8"), re.M)


def test_kunci_contoh_env_server_dikenal_backend():
    field = set(Settings.model_fields)
    asing = [k for k in _kunci_env(DEPLOY / "env.contoh")
             if k not in _VARIABEL_COMPOSE and _ALIAS_ENV.get(k, k.lower()) not in field]
    assert not asing, f"Kunci env.contoh tidak dibaca backend maupun compose: {asing}"


def test_contoh_env_server_tidak_berisi_rahasia():
    for baris in (DEPLOY / "env.contoh").read_text(encoding="utf-8").splitlines():
        kunci, _, nilai = baris.partition("=")
        if any(k in kunci for k in ("PASSWORD", "SECRET", "FERNET")):
            assert nilai == "", f"{kunci} di env.contoh harus kosong"


def test_berkas_env_server_diabaikan_git():
    assert "deploy/*.env" in (AKAR / ".gitignore").read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("folder", ["backend", "frontend"])
def test_copy_dockerfile_menunjuk_berkas_yang_ada(folder):
    akar = AKAR / folder
    teks = (akar / "Dockerfile").read_text(encoding="utf-8")
    for baris in re.findall(r"^COPY (?!--from)(.+)$", teks, re.M):
        for sumber in baris.split()[:-1]:
            assert (akar / sumber).exists(), f"{folder}/Dockerfile menyalin {sumber} yang tidak ada"


def test_dockerignore_backend_menahan_rahasia_dan_tes():
    abaikan = (AKAR / "backend" / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for pola in (".env", ".venv*/", "tests/", "backups/"):
        assert pola in abaikan


def test_compose_lingkungan_memasang_app_env_dan_env_file():
    dasar = (DEPLOY / "compose.yml").read_text(encoding="utf-8")
    assert "APP_ENV: ${APP_ENV}" in dasar and "127.0.0.1:${DMS_HTTP_PORT" in dasar
    for env in ("staging", "production"):
        teks = (DEPLOY / f"compose.{env}.yml").read_text(encoding="utf-8")
        assert teks.count(f"env_file: [{env}.env]") == 2, f"migrate dan backend {env} harus memuat {env}.env"


def test_nginx_meneruskan_api_tanpa_buffer():
    conf = (AKAR / "frontend" / "docker" / "nginx.conf").read_text(encoding="utf-8")
    assert "location /api/" in conf and "proxy_pass ${BACKEND_URL}/;" in conf
    assert "proxy_buffering off;" in conf


def test_image_backend_memvalidasi_konfigurasi_sebelum_uvicorn():
    # Dengan banyak worker, supervisor uvicorn menghidupkan ulang worker yang mati karena konfigurasi salah,
    # jadi kontainer tidak pernah keluar. Validasi harus jalan dulu di proses terpisah.
    teks = (AKAR / "backend" / "Dockerfile").read_text(encoding="utf-8")
    cmd = re.search(r"^CMD (.+)$", teks, re.M).group(1)
    assert cmd.index("import app.core.config") < cmd.index("exec uvicorn")


@pytest.mark.parametrize("mode,awal", [("docker", ["docker", "exec", "dms_pg", "pg_dump"]),
                                       ("langsung", ["pg_dump", "-h", "postgres", "-p", "5432"])])
def test_perintah_dump_init_db(monkeypatch, mode, awal):
    import init_db

    monkeypatch.setenv("BACKUP_PG_DUMP", mode)
    monkeypatch.setenv("CORE_DB_HOST", "postgres")
    monkeypatch.setenv("CORE_DB_PORT", "5432")
    monkeypatch.setenv("CORE_DB_USER", "postgres")
    perintah = init_db.perintah_dump("ai-dms")
    assert perintah[:len(awal)] == awal and perintah[-2:] == ["-d", "ai-dms"]
