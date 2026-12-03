"""Integrasi perbaikan review fase 1 terhadap core PostgreSQL nyata (CI: database baru dari init_db).

Setiap tes berjalan di dalam satu transaksi yang selalu di-rollback, jadi aman di core lokal maupun CI.
Hanya jalan bila core DB berada di localhost dan migrasi 047 sudah diterapkan.
"""
import asyncio
import uuid
from datetime import UTC, datetime, time

import pytest

from app.core.config import settings

pytestmark = pytest.mark.integration


async def _conn():
    import asyncpg
    if settings.core_db_host not in {"localhost", "127.0.0.1"}:
        pytest.skip("Integrasi fase 1 hanya untuk core DB lokal/CI.")
    try:
        conn = await asyncpg.connect(
            host=settings.core_db_host, port=settings.core_db_port, user=settings.core_db_user,
            password=settings.core_db_password, database=settings.core_db_name, timeout=5)
    except Exception:
        pytest.skip("Core PostgreSQL tidak aktif.")
    if not await conn.fetchval(
            "SELECT 1 FROM information_schema.columns WHERE table_name='users' AND column_name='token_version'"):
        await conn.close()
        pytest.skip("Migrasi 047 belum diterapkan.")
    return conn


def _jalan(fungsi):
    """Jalankan fungsi(conn) dalam transaksi yang selalu di-rollback."""
    async def utama():
        conn = await _conn()
        tx = conn.transaction()
        await tx.start()
        try:
            return await fungsi(conn)
        finally:
            await tx.rollback()
            await conn.close()
    return asyncio.run(utama())


async def _cabang_dan_sumber(conn):
    akhiran = uuid.uuid4().hex[:8]
    perusahaan, cabang = f"UJI{akhiran}", f"UJI{akhiran}_01"
    await conn.execute("INSERT INTO companies (code, name) VALUES ($1, $1)", perusahaan)
    await conn.execute("INSERT INTO branches (code, name, company_code) VALUES ($1, $1, $2)", cabang, perusahaan)
    sumber = await conn.fetchval(
        "INSERT INTO db_connections (name, db_host, db_name, db_username, db_password) "
        "VALUES ($1, 'localhost', 'x', 'x', 'x') RETURNING id", f"uji-{akhiran}")
    await conn.execute("INSERT INTO tenants (branch_code, db_connection_id) VALUES ($1, $2)", cabang, sumber)
    return cabang, sumber


def test_fk_registry_menolak_hapus_sumber_yang_dipakai():
    import asyncpg

    async def uji(conn):
        _, sumber = await _cabang_dan_sumber(conn)
        sp = conn.transaction()
        await sp.start()
        with pytest.raises(asyncpg.exceptions.ForeignKeyViolationError):
            await conn.execute("DELETE FROM db_connections WHERE id = $1", sumber)
        await sp.rollback()
    _jalan(uji)


def test_putus_lalu_sambung_ulang_mempertahankan_kb():
    from app.routers.admin import tenants
    from app.services.chat_pipeline import _SQL_TENANT

    async def uji(conn):
        cabang, sumber = await _cabang_dan_sumber(conn)
        await conn.execute("UPDATE tenants SET knowledge_base = '{\"catatan\": \"tetap\"}'::jsonb WHERE branch_code=$1",
                           cabang)
        await conn.execute(
            "UPDATE tenants SET is_active = FALSE, diputus_pada = CURRENT_TIMESTAMP, diputus_oleh = NULL "
            "WHERE branch_code = $1 AND diputus_pada IS NULL", cabang)
        baris = await conn.fetchrow(_SQL_TENANT, cabang)
        assert baris["tenant_aktif"] is False
        await conn.execute(tenants._SQL_SAMBUNG_ULANG, cabang, sumber)
        pulih = await conn.fetchrow("SELECT is_active, diputus_pada, knowledge_base FROM tenants WHERE branch_code=$1",
                                    cabang)
        assert pulih["is_active"] and pulih["diputus_pada"] is None
        assert "tetap" in str(pulih["knowledge_base"])
    _jalan(uji)


def test_tenant_diputus_tidak_dihitung_pemakai_bersama():
    from app.services.chat_pipeline import _SQL_TENANT

    async def uji(conn):
        cabang, sumber = await _cabang_dan_sumber(conn)
        cabang2, _ = await _cabang_dan_sumber(conn)
        await conn.execute("UPDATE tenants SET db_connection_id=$1, diputus_pada=CURRENT_TIMESTAMP, is_active=FALSE "
                           "WHERE branch_code=$2", sumber, cabang2)
        assert (await conn.fetchrow(_SQL_TENANT, cabang))["connection_tenant_count"] == 1
    _jalan(uji)


def test_token_version_naik_saat_password_diganti_dan_dinonaktifkan():
    from app.services import pengguna_admin

    async def uji(conn):
        uid = await conn.fetchval(
            "INSERT INTO users (username, password_hash, role) VALUES ($1, 'x', 'user') RETURNING id",
            f"uji_{uuid.uuid4().hex[:8]}")
        assert await conn.fetchval("SELECT token_version FROM users WHERE id=$1", uid) == 0
        await pengguna_admin.perbarui_pengguna(conn, uid, password="Rahasia-uji-12345")
        await pengguna_admin.set_status_pengguna(conn, uid, False)
        await pengguna_admin.set_status_pengguna(conn, uid, True)
        assert await conn.fetchval("SELECT token_version FROM users WHERE id=$1", uid) == 2
    _jalan(uji)


def test_admin_terakhir_ditolak_di_db_nyata():
    from fastapi import HTTPException
    from app.services import pengguna_admin

    async def uji(conn):
        await conn.execute("UPDATE users SET is_active = FALSE WHERE role = 'admin'")
        uid = await conn.fetchval(
            "INSERT INTO users (username, password_hash, role) VALUES ($1, 'x', 'admin') RETURNING id",
            f"uji_{uuid.uuid4().hex[:8]}")
        with pytest.raises(HTTPException):
            await pengguna_admin.pastikan_bukan_admin_terakhir(conn, uid, "menghapus")
    _jalan(uji)


def test_kueri_kuota_berjalan_dengan_rentang():
    from app.services.ai_entitlements import quota_usage

    async def uji(conn):
        hasil = await quota_usage(conn, {"branch_code": "TIDAK_ADA", "quota_period": "weekly",
                                         "quota_timezone": "Asia/Jakarta", "quota_reset_time": time(0)},
                                  now=datetime(2026, 12, 2, tzinfo=UTC))
        assert hasil["tokens_used"] == 0
    _jalan(uji)


def test_indeks_riwayat_dan_audit_ada():
    async def uji(conn):
        ada = {r["indexname"] for r in await conn.fetch("SELECT indexname FROM pg_indexes WHERE schemaname='public'")}
        if "idx_messages_percakapan" not in ada and not await conn.fetchval(
                "SELECT 1 FROM _migrations WHERE filename='048_indeks_riwayat_audit.sql'"):
            pytest.skip("Migrasi 048 belum diterapkan.")
        assert {"idx_messages_percakapan", "idx_conversations_pemilik", "idx_audit_logs_waktu",
                "idx_audit_logs_cabang_waktu", "idx_audit_logs_pengguna"} <= ada
    _jalan(uji)


def test_audit_wajib_menulis_di_transaksi_pemanggil():
    from app.services.admin_audit import catat_admin_wajib

    async def uji(conn):
        sebelum = await conn.fetchval("SELECT count(*) FROM audit_logs")
        await catat_admin_wajib(conn, {"user_id": None}, "uji-integrasi", "x")
        assert await conn.fetchval("SELECT count(*) FROM audit_logs") == sebelum + 1
    _jalan(uji)
