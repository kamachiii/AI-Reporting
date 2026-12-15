"""Periode `7_days` untuk semua daftar log admin: satu pola, batas tujuh hari kalender lokal."""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.routers.admin import _audit_param
from app.routers.admin._audit_param import PERIODE_POLA, rentang
from app.services.ai_usage import LOCAL_ZONE

ROUTER = Path(__file__).parents[1] / "app" / "routers" / "admin"


def test_tujuh_hari_adalah_tujuh_hari_kalender_lokal_termasuk_hari_ini():
    bounds, dari, sampai = rentang("7_days", None, None)
    mulai, akhir = bounds
    assert (dari, sampai) == (None, None)
    assert akhir - mulai == timedelta(days=7)
    # akhir = awal hari lokal berikutnya, mulai = awal hari lokal enam hari lalu
    assert akhir.astimezone(LOCAL_ZONE).time() == datetime.min.time()
    assert mulai <= datetime.now(timezone.utc) < akhir


def test_tujuh_hari_menolak_tanggal_khusus():
    with pytest.raises(HTTPException) as galat:
        rentang("7_days", "2026-12-01", None)
    assert galat.value.status_code == 400


def test_pola_periode_menerima_tujuh_hari_dan_menolak_lainnya():
    import re
    for sah in ("today", "7_days", "month", "year", "all", "custom"):
        assert re.match(PERIODE_POLA, sah), sah
    for tidak in ("7days", "7_days ", "week", "", "7_hari"):
        assert not re.match(PERIODE_POLA, tidak), tidak


@pytest.mark.parametrize("berkas", ["audit_logs.py", "audit_logs_turunan.py"])
def test_semua_router_log_memakai_satu_pola_periode(berkas):
    teks = (ROUTER / berkas).read_text(encoding="utf-8")
    assert "PERIODE_POLA" in teks
    assert "today|month|year|all|custom" not in teks
    assert hasattr(_audit_param, "PERIODE_POLA")
