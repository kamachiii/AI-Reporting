"""Review 2.4: batas baris guard, eksekusi, dan penanda terpotong berasal dari satu sumber (QUERY_ROW_CAP)."""
import re
from pathlib import Path

from app.core.config import settings
from app.services import batas_hasil, query_executor, sql_guard


def test_guard_eksekutor_dan_settings_sama():
    assert sql_guard.MAX_LIMIT == batas_hasil.MAX_LIMIT == settings.query_row_cap
    assert sql_guard.DEFAULT_LIMIT == batas_hasil.MAX_LIMIT
    assert query_executor.DEFAULT_ROW_CAP == batas_hasil.MAX_LIMIT


def test_tidak_ada_penanda_terpotong_dengan_literal_500():
    pola = re.compile(r"(>=|<=|<|>)\s*500\b|\[:500\]|preview_limit\D{0,20}500")
    akar = Path(__file__).resolve().parents[1] / "app"
    pelanggar = []
    for berkas in akar.rglob("*.py"):
        for no, baris in enumerate(berkas.read_text(encoding="utf-8").splitlines(), 1):
            kode = baris.split("#", 1)[0]
            konteks_baris = re.search(r"row|baris|truncat|terpotong|preview|count|sample", kode, re.I)
            if pola.search(kode) and konteks_baris and not kode.lstrip().startswith(('"', "'")):
                pelanggar.append(f"{berkas.relative_to(akar)}:{no}: {baris.strip()}")
    assert not pelanggar, "\n".join(pelanggar)
