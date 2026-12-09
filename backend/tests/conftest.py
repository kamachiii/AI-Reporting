"""
Konfigurasi pytest untuk backend.

Menjalankan test yang tidak butuh database:
    cd backend && .venv/Scripts/python -m pytest tests/ -v

Test yang butuh DB (integration) diberi marker @pytest.mark.integration
dan hanya jalan jika Docker Postgres hidup.
"""
import copy
import os
import sys

import pytest
from types import SimpleNamespace
from unittest.mock import AsyncMock

# Tes dokumentasi (test_docs_csp) memeriksa /docs: aktifkan sebelum app diimport. Default kode tetap tertutup.
os.environ.setdefault("API_DOCS_ENABLED", "true")
# Tes tidak boleh berbagi penghitung dengan Redis lokal (review 3.9).
os.environ.setdefault("RATE_LIMIT_BACKEND", "memory")

# Pastikan package app bisa diimport dari root backend/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture(autouse=True)
def isolated_vanna_runtime_defaults(monkeypatch):
    """Mock-based suites must not depend on the developer's local rollout flags.

    Native/switch tests opt into their target mode explicitly. This modifies
    only this test process, never .env, a running server or tenant configuration.
    """
    from app.core.config import settings
    monkeypatch.setattr(settings,'vanna_native_context_enabled',False)
    monkeypatch.setattr(settings,'vanna_answer_checks_enabled',True)
    # Flag perilaku lain dikunci: .env pengembang tidak boleh mengubah hasil unit test. Katalog dikunci mati
    # walau bawaannya nyala, karena memuatnya butuh core DB; tes yang menguji katalog menyalakannya sendiri.
    monkeypatch.setattr(settings,'katalog_runtime_enabled',False)
    monkeypatch.setattr(settings,'katalog_tanya_enabled',False)
    monkeypatch.setattr(settings,'vanna_deterministic_bypass_native',False)
    monkeypatch.setattr(settings,'vanna_narrative_brief',False)


@pytest.fixture(autouse=True)
def no_database_network_in_unit_tests(monkeypatch, request):
    """A missing fake must fail instead of using the developer's real DB."""
    if request.node.get_closest_marker('integration'):
        return
    import asyncpg

    async def unexpected_connection(*args, **kwargs):
        raise AssertionError('Unit test attempted a real PostgreSQL connection; inject a fake pool or mark a genuine integration test.')

    monkeypatch.setattr(asyncpg, 'connect', unexpected_connection)
    monkeypatch.setattr(asyncpg, 'create_pool', unexpected_connection)


@pytest.fixture
def mock_admin_audit_pool(monkeypatch):
    """Keep the audit decorator active, but use a separate in-memory pool."""
    pool = SimpleNamespace(execute=AsyncMock(return_value='INSERT 0 1'))
    monkeypatch.setattr('app.services.admin_audit.get_core_pool', AsyncMock(return_value=pool))
    return pool


# ---------------------------------------------------------------------------
# Fixture skema tenant (bentuk schema_config_json, lihat schema_introspector)
# yang mencerminkan skema dealer_dummy (seed_tenant_dummy.py) — dipakai test
# verifier (F2.3') TANPA koneksi DB nyata.
# ---------------------------------------------------------------------------
def _tabel(kolom, fks=None):
    return {
        "columns": [{"name": k, "type": t, "nullable": True, "default": None}
                    for k, t in kolom],
        "primary_key": ["id"],
        "foreign_keys": fks or [],
        "sample_rows": [],
    }


SCHEMA_CONFIG_DEALER = {
    "introspected_at": "2026-01-01T00:00:00+00:00",
    "tables": {
        "kendaraan": _tabel([
            ("id", "integer"), ("nomor_rangka", "character varying"),
            ("nomor_mesin", "character varying"), ("merek", "character varying"),
            ("model", "character varying"), ("tahun", "integer"),
            ("warna", "character varying"), ("harga_jual", "bigint"),
            ("status", "character varying"), ("tanggal_masuk", "date"),
        ]),
        "pelanggan": _tabel([
            ("id", "integer"), ("nama", "character varying"),
            ("no_telepon", "character varying"), ("email", "character varying"),
            ("alamat", "text"), ("kota", "character varying"),
            ("tanggal_daftar", "date"),
        ]),
        "penjualan": _tabel([
            ("id", "integer"), ("tanggal", "date"),
            ("pelanggan_id", "integer"), ("kendaraan_id", "integer"),
            ("harga_deal", "bigint"), ("metode_pembayaran", "character varying"),
            ("uang_muka", "bigint"), ("tenor_bulan", "integer"),
            ("nama_sales", "character varying"), ("catatan", "text"),
        ], [
            {"column": "pelanggan_id", "references_table": "pelanggan",
             "references_column": "id"},
            {"column": "kendaraan_id", "references_table": "kendaraan",
             "references_column": "id"},
        ]),
        "detail_penjualan": _tabel([
            ("id", "integer"), ("penjualan_id", "integer"),
            ("komponen", "character varying"), ("jumlah", "bigint"),
        ], [
            {"column": "penjualan_id", "references_table": "penjualan",
             "references_column": "id"},
        ]),
        "service_records": _tabel([
            ("id", "integer"), ("kendaraan_id", "integer"),
            ("pelanggan_id", "integer"), ("tanggal_service", "date"),
            ("jenis_service", "character varying"), ("biaya", "bigint"),
            ("km", "integer"), ("teknisi", "character varying"),
            ("keterangan", "text"),
        ], [
            {"column": "kendaraan_id", "references_table": "kendaraan",
             "references_column": "id"},
            {"column": "pelanggan_id", "references_table": "pelanggan",
             "references_column": "id"},
        ]),
    },
}


@pytest.fixture
def schema_config_dealer():
    """Salinan skema dealer_dummy untuk satu test (bebas dimodifikasi)."""
    return copy.deepcopy(SCHEMA_CONFIG_DEALER)


def pytest_configure(config):
    config.addinivalue_line("markers", "integration: tanda pengujian yang membutuhkan database nyata")
    config.addinivalue_line("markers", "contract: kontrak guard/validator (accept valid, reject invalid, reject tanpa bukti)")

