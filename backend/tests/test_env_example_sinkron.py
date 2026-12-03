"""Review 2.6: setiap variabel lingkungan yang dibaca aplikasi terdokumentasi di .env.example."""
import re
from pathlib import Path

from app.core.config import Settings

AKAR = Path(__file__).resolve().parents[1]
# Field yang sengaja tidak dapat diatur lewat env (konstanta keamanan).
TETAP = {"ALGORITHM"}


def _terdokumentasi() -> set[str]:
    return set(re.findall(r"^#?\s*([A-Z][A-Z0-9_]+)\s*=", (AKAR / ".env.example").read_text(encoding="utf-8"), re.M))


def test_setiap_field_settings_terdokumentasi():
    sumber = (AKAR / "app/core/config.py").read_text(encoding="utf-8")
    ada = _terdokumentasi()
    hilang = []
    for nama in Settings.model_fields:
        cocok = re.search(rf"^\s+{nama}\s*:.*?(?:os\.getenv\(\s*\n?\s*[\"']([A-Z0-9_]+))?", sumber, re.M | re.S)
        blok = sumber[cocok.start():cocok.start() + 300] if cocok else ""
        nama_env = re.search(r"os\.getenv\(\s*[\"']([A-Z0-9_]+)", blok.split("\n    ", 2)[0] + blok[:200])
        kandidat = {nama.upper()} | ({nama_env.group(1)} if nama_env else set())
        if not (kandidat & ada) and nama.upper() not in TETAP:
            hilang.append(nama)
    assert not hilang, hilang


def test_env_yang_dibaca_modul_terdokumentasi():
    ada = _terdokumentasi()
    pola = re.compile(r"(?:getenv|environ\.get)\(\s*[\"']([A-Z][A-Z0-9_]{3,})[\"']")
    hilang = {}
    for berkas in (AKAR / "app").rglob("*.py"):
        for nama in pola.findall(berkas.read_text(encoding="utf-8")):
            if nama not in ada:
                hilang.setdefault(nama, berkas.name)
    assert not hilang, hilang
