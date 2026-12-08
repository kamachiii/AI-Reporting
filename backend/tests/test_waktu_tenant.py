"""Zona waktu data tenant (Fase 1.4): frasa relatif dihitung di zona cabang, bukan jam server atau tahun tetap."""
import asyncio
from datetime import datetime, timezone

import asyncpg
import pytest
from pydantic import ValidationError

from app.routers.admin.tenants import TenantZonaWaktuUpdate
from app.services import tenant_admin_data, waktu_tenant
from app.services.database_source import _tenant
from app.services.fanout_engine import _ekstrak_temporal_dari_pertanyaan
from app.services.scope_resolver import SemanticScopeResolver

pytestmark = pytest.mark.contract

# 31 Desember 2026 pukul 18.00 UTC: di Jakarta (UTC+7) sudah 1 Januari 2027, di UTC masih 2026.
SAAT_INI = datetime(2026, 12, 31, 18, 0, tzinfo=timezone.utc)


class _JamTetap(datetime):
    @classmethod
    def now(cls, tz=None):
        return SAAT_INI.astimezone(tz) if tz else SAAT_INI.replace(tzinfo=None)


@pytest.fixture
def jam_tetap(monkeypatch):
    monkeypatch.setattr(waktu_tenant, "datetime", _JamTetap)


@pytest.fixture
def tenant_zona():
    tokens = []

    def pasang(baris):
        tokens.append(_tenant.set(baris))
    yield pasang
    for token in reversed(tokens):
        _tenant.reset(token)


@pytest.mark.parametrize("nama,sah", [
    ("Asia/Jakarta", True), ("Asia/Makassar", True), ("Asia/Jayapura", True), ("UTC", True),
    ("", False), ("   ", False), (None, False), ("Asia/Bekasi", False), ("WIB", False),
    ("../etc/passwd", False), ("A" * 101, False), (7, False),
])
def test_zona_valid(nama, sah):
    assert waktu_tenant.zona_valid(nama) is sah


def test_tanpa_tenant_memakai_jakarta(jam_tetap):
    assert waktu_tenant.zona_aktif() == "Asia/Jakarta"
    assert waktu_tenant.tahun_ini() == 2027


@pytest.mark.parametrize("baris", [{}, {"zona_waktu_data": None}, {"zona_waktu_data": "Bukan/Zona"}])
def test_zona_tenant_kosong_atau_rusak_jatuh_ke_jakarta(baris, tenant_zona):
    tenant_zona(baris)
    assert waktu_tenant.zona_aktif() == "Asia/Jakarta"


def test_tahun_mengikuti_zona_tenant(jam_tetap, tenant_zona):
    tenant_zona({"zona_waktu_data": "UTC"})
    assert waktu_tenant.tahun_ini() == 2026
    assert waktu_tenant.hari_ini().isoformat() == "2026-12-31"
    assert waktu_tenant.tahun_ini("Asia/Jayapura") == 2027


def test_scope_resolver_tahun_ini_dan_tahun_lalu(jam_tetap, tenant_zona):
    tenant_zona({"zona_waktu_data": "UTC"})
    assert SemanticScopeResolver.resolve_from_query("penjualan tahun ini").period == "2026"
    assert SemanticScopeResolver.resolve_from_query("penjualan tahun lalu").period == "2025"
    tenant_zona({"zona_waktu_data": "Asia/Jakarta"})
    assert SemanticScopeResolver.resolve_from_query("penjualan tahun ini").period == "2027"


def test_fanout_menulis_rentang_literal_tanpa_current_date(jam_tetap, tenant_zona):
    tenant_zona({"zona_waktu_data": "Asia/Jakarta"})
    teks = _ekstrak_temporal_dari_pertanyaan("omzet dan servis tahun ini")
    assert "'2027-01-01'" in teks and "'2028-01-01'" in teks
    assert "Do not use CURRENT_DATE" in teks
    lalu = _ekstrak_temporal_dari_pertanyaan("omzet dan servis tahun lalu")
    assert "'2026-01-01'" in lalu and "'2027-01-01'" in lalu


def test_payload_admin_menolak_zona_tidak_sah():
    assert TenantZonaWaktuUpdate(zona_waktu_data=" Asia/Makassar ").zona_waktu_data == "Asia/Makassar"
    for nilai in ("", "Asia/Bekasi", "WITA"):
        with pytest.raises(ValidationError):
            TenantZonaWaktuUpdate(zona_waktu_data=nilai)


class _Pool:
    def __init__(self, hasil=None, galat=None):
        self.hasil, self.galat, self.panggilan = hasil, galat, []

    async def execute(self, sql, *args):
        self.panggilan.append((sql, args))
        if self.galat:
            raise self.galat
        return self.hasil


def test_ubah_zona_waktu_berparameter_dan_melaporkan_tenant_hilang():
    pool = _Pool("UPDATE 1")
    assert asyncio.run(tenant_admin_data.ubah_zona_waktu(pool, "TST_01", "Asia/Makassar")) is True
    sql, args = pool.panggilan[0]
    assert "$1" in sql and "$2" in sql and "diputus_pada IS NULL" in sql
    assert args == ("TST_01", "Asia/Makassar")
    assert asyncio.run(tenant_admin_data.ubah_zona_waktu(_Pool("UPDATE 0"), "X", "UTC")) is False


def test_ubah_zona_waktu_sebelum_migrasi():
    pool = _Pool(galat=asyncpg.UndefinedColumnError("column zona_waktu_data does not exist"))
    with pytest.raises(tenant_admin_data.MigrasiBelumDiterapkan):
        asyncio.run(tenant_admin_data.ubah_zona_waktu(pool, "TST_01", "UTC"))
