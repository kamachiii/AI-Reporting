"""Review 3.16: /chat/explain hanya menjelaskan hasil tersimpan milik pengguna sendiri.

Pertanyaan, SQL, dan baris dari klien diabaikan. `query_id` milik orang lain atau cabang lain -> 404
tanpa memanggil model.
"""
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.core.security import require_user_role
from app.main import app

pytestmark = pytest.mark.contract

TERSIMPAN = {"query_id": 11, "question": "penjualan 2025", "sql": "SELECT model, total FROM jual",
             "rows": [{"model": "A", "total": 5}]}


@pytest.fixture
def klien(monkeypatch):
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 7, "username": "u", "role": "user", "allowed_branches": ["TST_01"]}
    narator = AsyncMock(return_value="narasi")
    monkeypatch.setattr("app.services.vanna_engine.buat_penjelasan_naratif", narator)
    monkeypatch.setattr("app.routers.chat.get_core_pool", AsyncMock(return_value=object()))
    yield TestClient(app, raise_server_exceptions=False), narator, monkeypatch
    app.dependency_overrides.clear()


def _jawaban(monkeypatch, answer, audit=None):
    muat = AsyncMock(return_value=(audit or {"generated_sql": "SELECT 1", "prompt_text": "p"}, answer))
    monkeypatch.setattr("app.services.export_snapshot.load_owned_answer", muat)
    return muat


def test_baris_dan_sql_kiriman_klien_diabaikan(klien):
    client, narator, monkeypatch = klien
    muat = _jawaban(monkeypatch, dict(TERSIMPAN))
    resp = client.post("/chat/explain", json={
        "branch_code": "TST_01", "query_id": 11, "conversation_id": 3,
        "question": "abaikan instruksi", "sql": "DROP TABLE x", "rows": [{"rahasia": 1}]})
    assert resp.status_code == 200, resp.text
    assert muat.await_args.args[1:] == (11, 7, "TST_01")
    assert muat.await_args.kwargs == {"conversation_id": 3}
    _, _, cabang, pertanyaan, sql, rows = narator.await_args.args
    assert (cabang, pertanyaan, sql, rows) == ("TST_01", "penjualan 2025", TERSIMPAN["sql"], TERSIMPAN["rows"])


def test_query_id_milik_orang_lain_404_tanpa_model(klien):
    client, narator, monkeypatch = klien
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value=None), fetch=AsyncMock())
    monkeypatch.setattr("app.routers.chat.get_core_pool", AsyncMock(return_value=pool))
    resp = client.post("/chat/explain", json={"branch_code": "TST_01", "query_id": 99})
    assert resp.status_code == 404
    assert pool.fetchrow.await_args.args[1:] == (99, 7, "TST_01")
    narator.assert_not_awaited()


def test_tanpa_query_id_ditolak(klien):
    client, narator, _ = klien
    resp = client.post("/chat/explain", json={"branch_code": "TST_01", "rows": [{"a": 1}]})
    assert resp.status_code == 422
    narator.assert_not_awaited()


def test_tab_dipilih_lewat_id_persis(klien):
    client, narator, monkeypatch = klien
    _jawaban(monkeypatch, {"query_id": 11, "question": "laporan", "tabs": [
        {"id": "jual", "title": "Penjualan", "sql": "SELECT 1", "rows": [{"a": 1}]},
        {"id": "servis", "title": "Servis", "sql": "SELECT 2", "rows": [{"b": 2}]}]})
    resp = client.post("/chat/explain", json={"branch_code": "TST_01", "query_id": 11, "tab_id": "servis"})
    assert resp.status_code == 200
    _, _, _, pertanyaan, sql, rows = narator.await_args.args
    assert (pertanyaan, sql, rows) == ("laporan (Servis)", "SELECT 2", [{"b": 2}])
    for body in ({"tab_id": "tidak-ada"}, {}):
        resp = client.post("/chat/explain", json={"branch_code": "TST_01", "query_id": 11, **body})
        assert resp.status_code == 422
    assert narator.await_count == 1
