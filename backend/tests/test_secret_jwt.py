"""Review 1.3: nilai contoh JWT_SECRET_KEY di repo tidak boleh lolos validasi startup."""
import re
from pathlib import Path

import pytest

from app.core.config import periksa_secret_jwt

AKAR = Path(__file__).resolve().parents[2]


def _placeholder_di_repo():
    nilai = set()
    for berkas in (AKAR / "backend" / ".env.example", AKAR / "Readme.md"):
        if berkas.exists():
            nilai |= set(re.findall(r"^JWT_SECRET_KEY=(\S+)", berkas.read_text(encoding="utf-8"), re.M))
    return sorted(nilai)


def test_placeholder_repo_ditemukan():
    assert _placeholder_di_repo(), "tes ini harus melihat nilai contoh di .env.example/Readme"


@pytest.mark.parametrize("nilai", _placeholder_di_repo() + ["super_secret_key_change_me"])
def test_nilai_contoh_di_repo_ditolak(nilai):
    assert periksa_secret_jwt(nilai)


@pytest.mark.parametrize("nilai", ["", "pendek", "a" * 48, "ab" * 30])
def test_kosong_pendek_atau_berulang_ditolak(nilai):
    assert periksa_secret_jwt(nilai)


def test_secret_acak_lolos():
    import secrets
    assert periksa_secret_jwt(secrets.token_urlsafe(48)) == []
