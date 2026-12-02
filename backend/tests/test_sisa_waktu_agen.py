"""Review 1.11: timeout agent memakai SISA anggaran permintaan, bukan anggaran penuh.

Dengan anggaran penuh, pembatalan luar selalu menang sehingga jalur TIMEOUT terstruktur (hasil per tab, SQL
terakhir) tidak pernah terjadi, dan audit timeout menyimpan generated_sql=None padahal SQL sudah jalan.
"""
import inspect
import time

from app.services import chat_deadline, vanna_engine
from app.services.chat_deadline import request_state, sisa_waktu


def test_tanpa_tenggat_memakai_bawaan():
    token = request_state.set(None)
    try:
        assert sisa_waktu(300) == 300
    finally:
        request_state.reset(token)


def test_sisa_dikurangi_waktu_terpakai_dan_margin():
    token = request_state.set({'tenggat': time.monotonic() + 100})
    try:
        sisa = sisa_waktu(300)
        assert 100 - chat_deadline.MARGIN_PEMBERSIHAN_DETIK - 1 < sisa <= 100 - chat_deadline.MARGIN_PEMBERSIHAN_DETIK
    finally:
        request_state.reset(token)


def test_tenggat_lewat_tetap_minimal_satu_detik():
    token = request_state.set({'tenggat': time.monotonic() - 10})
    try:
        assert sisa_waktu(300) == 1.0
    finally:
        request_state.reset(token)


def test_engine_dan_router_memakai_tenggat():
    src = inspect.getsource(vanna_engine._jalankan_mode_vanna_sdk)
    assert "timeout_seconds=settings.chat_request_timeout_seconds" not in src
    assert src.count("timeout_seconds=sisa_waktu(settings.chat_request_timeout_seconds)") == 2
    from app.routers import chat
    budget = inspect.getsource(chat._with_chat_budget)
    assert "'tenggat':time.monotonic()" in budget and "generated_sql=state.get('sql_terakhir')" in budget
