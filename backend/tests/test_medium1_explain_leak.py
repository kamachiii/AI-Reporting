"""Regresi MEDIUM-1: /chat/explain tidak membocorkan teks exception internal.

Sebelum perbaikan, handler menulis:
    raise HTTPException(status_code=500,
                        detail=f"Gagal membuat penjelasan naratif: {e}")
sehingga pesan exception apa pun (path file, struktur DB, versi library)
terkirim ke klien lewat JSON `detail` — bahan rekonesans.

Kontrak yang dijaga test ini:
1. Respons 500 dengan pesan GENERIK (tanpa teks exception).
2. Teks exception rahasia TIDAK muncul di body respons.
3. Logger server (app.routers.chat) TETAP merekam exception utuh (caplog).
"""
import logging
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_user_role
from app.main import app

# Pesan exception yang sengaja "rahasia" — tidak boleh sampai ke klien.
SECRET_INTERNAL = "SECRET_INTERNAL_XYZ"
PESAN_GENERIK = "Gagal membuat penjelasan naratif. Silakan coba lagi."


@pytest.fixture
def client_user(monkeypatch):
    """Client dengan guard user di-override + pool core dipalsukan.

    `get_core_pool` di-patch agar test tidak bergantung pool asyncpg nyata;
    endpoint hanya meneruskan pool ke fungsi narasi (yang di-mock).
    """
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 990001, "username": "tester_medium1", "role": "user",
        "allowed_branches": ["TST_01"],
    }
    monkeypatch.setattr("app.routers.chat.get_core_pool",
                        AsyncMock(return_value=object()))
    # Review 3.16: explain memuat jawaban tersimpan milik sendiri lewat query_id.
    monkeypatch.setattr("app.services.export_snapshot.load_owned_answer", AsyncMock(return_value=(
        {"generated_sql": "SELECT 1", "prompt_text": "penjualan 2025"},
        {"query_id": 11, "question": "penjualan 2025", "rows": [{"a": 1}]})))
    client = TestClient(app, raise_server_exceptions=False)
    yield client
    app.dependency_overrides.clear()


def _panggil_explain(client):
    return client.post("/chat/explain", json={"branch_code": "TST_01", "query_id": 11})


def test_explain_error_tidak_bocor_ke_respons_dan_masuk_log(client_user, caplog):
    """Exception provider AI -> 500 generik; rahasia hanya ada di log server."""
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.buat_penjelasan_naratif",
                   AsyncMock(side_effect=RuntimeError(SECRET_INTERNAL))):
            resp = _panggil_explain(client_user)

    # 1. Status tetap 500, bukan 200/4xx.
    assert resp.status_code == 500, resp.text[:300]

    # 2. Body respons tidak memuat teks exception internal.
    assert SECRET_INTERNAL not in resp.text
    detail = resp.json()["detail"]
    assert detail == PESAN_GENERIK

    # 3. Logger server tetap merekam detail penuh (termasuk pesan rahasia).
    assert SECRET_INTERNAL in caplog.text


def test_explain_error_mencatat_traceback(client_user, caplog):
    """logger.exception -> traceback utuh tersimpan (bukan cuma pesan)."""
    with caplog.at_level(logging.ERROR, logger="app.routers.chat"):
        with patch("app.services.vanna_engine.buat_penjelasan_naratif",
                   AsyncMock(side_effect=ValueError(SECRET_INTERNAL))):
            resp = _panggil_explain(client_user)

    assert resp.status_code == 500
    assert SECRET_INTERNAL not in resp.text
    record = next(r for r in caplog.records if r.name == "app.routers.chat")
    assert record.exc_info is not None
