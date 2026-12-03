"""Review 2.7: produksi tidak membawa alat tes atau driver POC; semua pin produksi terkunci di constraints."""
import re
from pathlib import Path

AKAR = Path(__file__).resolve().parents[1]


def _pin(berkas):
    hasil = {}
    for baris in (AKAR / berkas).read_text(encoding="utf-8").splitlines():
        baris = baris.split("#", 1)[0].strip()
        m = re.match(r"([A-Za-z0-9_.\-]+)(?:\[[^\]]+\])?==([^\s;]+)", baris)
        if m:
            hasil[m.group(1).lower().replace("_", "-")] = m.group(2)
    return hasil


def test_produksi_tanpa_pytest_dan_psycopg2():
    prod = _pin("requirements.txt")
    assert not {"pytest", "pytest-cov", "psycopg2-binary"} & set(prod)
    assert "pytest" in _pin("requirements-dev.txt") and "psycopg2-binary" in _pin("requirements-poc.txt")


def test_constraints_sama_dengan_pin_langsung():
    kunci = _pin("constraints.txt")
    for berkas in ("requirements.txt", "requirements-dev.txt", "requirements-poc.txt"):
        for nama, versi in _pin(berkas).items():
            assert kunci.get(nama) == versi, f"{berkas}: {nama}=={versi} tidak cocok dengan constraints ({kunci.get(nama)})"
