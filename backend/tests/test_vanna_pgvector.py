"""Unit test untuk Vanna pgvector service dan admin training router."""
from unittest.mock import AsyncMock, patch, MagicMock

import pytest

from app.services.vanna_pgvector import (
    hitung_embedding,
    cari_konteks_pgvector,
    latih_pertanyaan_sql,
)
from app.services.vanna_engine import ambil_konteks_vanna


@pytest.mark.anyio
async def test_hitung_embedding_local():
    # sentence-transformers (model lokal all-MiniLM-L6-v2) adalah dependency
    # OPSIONAL yang berat (~2GB bersama torch) dan sengaja TIDAK ada di
    # requirements.txt -- moda cloud API tetap berfungsi tanpanya, dan import-nya
    # memang lazy di dalam _get_local_model(). Test ini juga mengunduh model
    # ~80MB dari HuggingFace saat pertama kali jalan, sehingga tidak cocok jadi
    # gerbang CI. Skip bila dependency tidak tersedia agar CI deterministik;
    # di mesin dev yang punya sentence-transformers test ini tetap dijalankan.
    pytest.importorskip("sentence_transformers")
    # Menguji embedding lokal menghasilkan list float berdimensi 384
    vec = await hitung_embedding("omzet penjualan kendaraan", provider="local")
    assert isinstance(vec, list)
    assert len(vec) == 384
    assert all(isinstance(x, float) for x in vec)


@pytest.mark.anyio
async def test_cari_konteks_pgvector_tidak_mengambil_contoh_sql():
    fake_pool = AsyncMock()
    fake_pool.fetch = AsyncMock(return_value=[
        {"content": "Table untt_penjualan (nomor, hjakhir, tanggal)", "item_type": "ddl"},
        {"content": "Gunakan tanggal invoice untuk periode penjualan", "item_type": "business_rule"},
    ])

    with patch("app.services.vanna_pgvector.hitung_embedding", return_value=[0.1] * 384):
        ctx, tables = await cari_konteks_pgvector(
            fake_pool, branch_code="TST_01", question="omzet penjualan", limit=5
        )

    assert "untt_penjualan" in ctx
    assert "Gunakan tanggal invoice" in ctx
    assert "Example SQL:" not in ctx
    assert "untt_penjualan" in tables
    query = fake_pool.fetch.call_args.args[0]
    assert "item_type <> 'sql_example'" in query


@pytest.mark.anyio
async def test_fallback_global_pgvector_mengecualikan_contoh_sql():
    fake_pool = AsyncMock()
    fake_pool.fetch = AsyncMock(side_effect=[[], []])

    with patch("app.services.vanna_pgvector.hitung_embedding", return_value=[0.1] * 384):
        await cari_konteks_pgvector(fake_pool, "TST_01", "omzet penjualan")

    assert fake_pool.fetch.await_count == 2
    fallback_query = fake_pool.fetch.call_args_list[1].args[0]
    assert "sql_example IS NULL" in fallback_query


@pytest.mark.anyio
async def test_fallback_teks_tidak_mengambil_contoh_sql():
    fake_pool = AsyncMock()
    fake_pool.fetch = AsyncMock(return_value=[
        {"content": "Table untt_penjualan (nomor, hjakhir)"},
        {"content": "Gunakan tanggal invoice untuk periode penjualan"},
    ])

    with patch("app.services.vanna_engine.cari_konteks_pgvector", side_effect=RuntimeError("pgvector down")):
        ctx, _ = await ambil_konteks_vanna(fake_pool, "omzet penjualan", "TST_01")

    assert "Table untt_penjualan" in ctx
    assert "Gunakan tanggal invoice" in ctx
    assert "Example SQL:" not in ctx
    assert fake_pool.fetch.await_count == 1
    assert "sql_example" not in fake_pool.fetch.call_args.args[0]


@pytest.mark.anyio
async def test_latih_pertanyaan_sql_mock():
    """SQL sah + skema tenant tersedia -> tersimpan (status success)."""
    fake_pool = AsyncMock()
    fake_pool.fetchrow = AsyncMock(return_value={"id": 42})

    skema = {"tables": {"untt_penjualan": {"columns": [
        {"name": "nomor"}, {"name": "tanggal"}, {"name": "hjakhir"}]}}}

    with patch("app.services.vanna_pgvector.hitung_embedding", return_value=[0.1] * 384):
        res = await latih_pertanyaan_sql(
            fake_pool,
            branch_code="TST_01",
            question="Total unit terjual 2025",
            sql="SELECT COUNT(*) FROM untt_penjualan",
            schema_config=skema,
        )
        assert res["status"] == "success"
        assert res["id"] == 42
        assert res["branch_code"] == "TST_01"


def test_chat_explain_endpoint(monkeypatch):
    monkeypatch.setattr('app.routers.chat.get_core_pool', AsyncMock(return_value=object()))
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.security import require_user_role

    client = TestClient(app)
    app.dependency_overrides[require_user_role] = lambda: {
        "user_id": 1,
        "username": "tester01",
        "role": "user",
        "allowed_branches": ["TST_01"]
    }
    try:
        with patch("app.services.vanna_engine.buat_penjelasan_naratif", return_value="Tren penjualan stabil dan meningkat 15%."):
            resp = client.post("/chat/explain", json={
                "branch_code": "TST_01",
                "question": "penjualan 2025",
                "sql": "SELECT 1;",
                "rows": [{"a": 1}]
            })
            assert resp.status_code == 200
            assert resp.json()["narasi"] == "Tren penjualan stabil dan meningkat 15%."
    finally:
        app.dependency_overrides.pop(require_user_role, None)


def test_admin_vanna_train_endpoint(mock_admin_audit_pool, monkeypatch):
    monkeypatch.setattr('app.routers.admin.vanna_training.get_core_pool', AsyncMock(return_value=object()))
    from fastapi.testclient import TestClient
    from app.main import app
    from app.core.security import require_admin_role

    client = TestClient(app)
    app.dependency_overrides[require_admin_role] = lambda: {
        "user_id": 99,
        "username": "admin",
        "role": "admin"
    }
    try:
        with patch("app.routers.admin.vanna_training.latih_pertanyaan_sql", return_value={"status": "success", "id": 101}):
            resp = client.post("/admin/vanna/train", json={
                "branch_code": "TST_01",
                "question": "penjualan 2025",
                "sql": "SELECT 1;"
            })
            assert resp.status_code == 200
            assert resp.json()["id"] == 101
    finally:
        app.dependency_overrides.pop(require_admin_role, None)
