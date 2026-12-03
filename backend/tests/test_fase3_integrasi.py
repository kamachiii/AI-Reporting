"""Integrasi perbaikan review fase 3 terhadap core PostgreSQL nyata (transaksi selalu di-rollback)."""
import uuid

import pytest

from app.services.vanna_conversation_store import CoreConversationStore, NativeContextConflict
from tests.test_fase1_integrasi import _cabang_dan_sumber, _jalan

pytestmark = pytest.mark.integration


async def _percakapan(conn):
    cabang, _ = await _cabang_dan_sumber(conn)
    user_id = await conn.fetchval(
        "INSERT INTO users (username, password_hash, role) VALUES ($1, 'x', 'user') RETURNING id",
        f"uji{uuid.uuid4().hex[:8]}")
    percakapan = await conn.fetchval(
        "INSERT INTO conversations (user_id, branch_code, title) VALUES ($1, $2, 'uji') RETURNING id", user_id, cabang)
    return percakapan, user_id, cabang


def test_lease_kedaluwarsa_menolak_patch_state_dan_lease_aktif_menulis():
    async def uji(conn):
        percakapan, user_id, cabang = await _percakapan(conn)
        store = CoreConversationStore(conn, percakapan, user_id, cabang)
        await store.acquire_lease(330)
        await store.patch_state({"active_request": {"periods": ["2024"]}})
        assert (await store.load_state())["active_request"] == {"periods": ["2024"]}
        await conn.execute("UPDATE vanna_conversation_states SET processing_until=now()-interval '1 second' "
                           "WHERE conversation_id=$1", percakapan)
        with pytest.raises(NativeContextConflict):
            await store.patch_state({"active_request": {"periods": ["2099"]}})
        assert (await store.load_state())["active_request"] == {"periods": ["2024"]}
        # Permintaan lain mengambil lease yang habis; tulisan pemegang lama tetap ditolak.
        lain = CoreConversationStore(conn, percakapan, user_id, cabang)
        await lain.acquire_lease(330)
        await lain.patch_state({"period": "baru"})
        with pytest.raises(NativeContextConflict):
            await store.patch_state({"period": "lama"})
        assert (await lain.load_state())["period"] == "baru"
    _jalan(uji)


def test_role_kustom_baru_tanpa_aturan_sumber_default_tolak_dan_aturan_eksplisit_berlaku():
    from app.services.role_guard import RoleDitolak, ambil_izin_role, komposisikan_izin

    async def uji(conn):
        if not await conn.fetchval("SELECT 1 FROM information_schema.columns WHERE table_name='role_source_permissions' "
                                   "AND column_name='diisi_migrasi_049'"):
            pytest.skip("Migrasi 049 belum diterapkan.")
        _, sumber = await _cabang_dan_sumber(conn)
        role = f"uji_{uuid.uuid4().hex[:8]}"
        await conn.execute("INSERT INTO role_registry (role, label, description, requires_source_mapping) "
                           "VALUES ($1, $1, '', TRUE)", role)
        await conn.execute("INSERT INTO role_permissions (role, permission_mode, allowed_tables, denied_tables, "
                           "denied_columns, allowed_branches_mode) VALUES ($1, 'unrestricted', '{}', '{}', '{}', 'own')", role)
        izin = await ambil_izin_role(conn, role, sumber)
        assert izin["mapping_missing"] is True
        with pytest.raises(RoleDitolak):
            komposisikan_izin([], [], izin, {"sales_header": ["id"]})
        await conn.execute("INSERT INTO role_source_permissions (role, db_connection_id, permission_mode, allowed_tables) "
                           "VALUES ($1, $2, 'allow', ARRAY['sales_header'])", role, sumber)
        izin = await ambil_izin_role(conn, role, sumber)
        assert "mapping_missing" not in izin
        assert komposisikan_izin([], [], izin, {"sales_header": ["id"], "lain": ["id"]})[0] == ["sales_header"]
    _jalan(uji)


def test_migrasi_yang_sudah_diterapkan_lalu_diubah_ditolak(tmp_path, monkeypatch):
    """Review 3.1: checksum dicatat, isi berubah -> ditolak sebelum migrasi lain jalan, catatan lama diisi."""
    import init_db

    monkeypatch.setattr(init_db, "MIGRATIONS_DIR", str(tmp_path))
    nama = f"999_uji_{uuid.uuid4().hex[:6]}.sql"
    berkas = tmp_path / nama
    berkas.write_text("CREATE TEMP TABLE uji_checksum (id int);\n", encoding="utf-8")

    async def uji(conn):
        await init_db.run_migrations(conn)
        tersimpan = await conn.fetchval("SELECT checksum FROM _migrations WHERE filename=$1", nama)
        assert tersimpan == init_db.checksum_migrasi(berkas.read_text(encoding="utf-8"))
        await init_db.run_migrations(conn)  # tidak berubah -> tidak dijalankan ulang, tidak galat
        berkas.write_text("CREATE TEMP TABLE uji_checksum (id bigint);\n", encoding="utf-8")
        (tmp_path / "9999_baru.sql").write_text("CREATE TEMP TABLE tidak_boleh_jalan (id int);\n", encoding="utf-8")
        with pytest.raises(init_db.MigrasiBerubah, match=nama):
            await init_db.run_migrations(conn)
        assert not await conn.fetchval("SELECT 1 FROM _migrations WHERE filename='9999_baru.sql'")
        # Catatan lama tanpa checksum (database sebelum 3.1) diisi, bukan ditolak.
        await conn.execute("UPDATE _migrations SET checksum=NULL WHERE filename=$1", nama)
        (tmp_path / "9999_baru.sql").unlink()
        await init_db.run_migrations(conn)
        assert await conn.fetchval("SELECT checksum FROM _migrations WHERE filename=$1", nama) == \
            init_db.checksum_migrasi(berkas.read_text(encoding="utf-8"))
    _jalan(uji)


def test_batas_laju_redis_nyata_menghitung_atomik_dan_dibagi(monkeypatch):
    """Review 3.9: INCR/EXPIRE di Redis nyata; dua koneksi klien melihat hitungan yang sama."""
    import asyncio

    import redis.asyncio as redis_lib

    from app.core.config import settings
    from app.services import batas_laju

    async def uji():
        klien_a = redis_lib.from_url(settings.redis_url, decode_responses=True)
        klien_b = redis_lib.from_url(settings.redis_url, decode_responses=True)
        try:
            await klien_a.ping()
        except Exception:
            pytest.skip("Redis lokal tidak aktif.")
        nama = f"uji:{uuid.uuid4().hex}"
        try:
            async def a():
                return klien_a

            async def b():
                return klien_b
            monkeypatch.setattr(batas_laju, "_klien", a)
            hasil = await asyncio.gather(*(batas_laju.tambah(nama, 60) for _ in range(10)))
            assert sorted(hasil) == list(range(1, 11))
            monkeypatch.setattr(batas_laju, "_klien", b)
            assert await batas_laju.jumlah(nama, 60) == 10
            assert 0 < await klien_b.ttl(batas_laju._kunci(nama, 60)) <= 120
        finally:
            await batas_laju.hapus(nama, 60)
            await klien_a.aclose()
            await klien_b.aclose()
    asyncio.run(uji())


def test_eval_run_satu_berjalan_per_cabang_dan_kasus_tersimpan_di_db_nyata():
    """Review 3.7: indeks unik parsial menolak run kedua, kemajuan tersimpan, run macet dibebaskan."""
    from app.services import eval_job

    async def uji(conn):
        if not await conn.fetchval("SELECT 1 FROM information_schema.columns WHERE table_name='eval_runs' "
                                   "AND column_name='status'"):
            pytest.skip("Migrasi 050 belum diterapkan.")
        cabang, _ = await _cabang_dan_sumber(conn)
        tenant_id = await conn.fetchval("SELECT id FROM tenants WHERE branch_code=$1", cabang)
        class PerPernyataan:
            """Meniru pool autocommit: tiap pernyataan di savepoint sendiri dalam transaksi uji."""
            async def execute(self, *a):
                async with conn.transaction():
                    return await conn.execute(*a)

            async def fetchval(self, *a):
                async with conn.transaction():
                    return await conn.fetchval(*a)
        pool = PerPernyataan()
        run_id = await eval_job.mulai_run(pool, tenant_id, dijalankan_oleh="admin", penguji="u")
        with pytest.raises(eval_job.RunSedangBerjalan) as galat:
            await eval_job.mulai_run(pool, tenant_id, dijalankan_oleh="admin", penguji="u")
        assert galat.value.run_id == run_id
        await eval_job.simpan_kemajuan(conn, run_id, [{"id": 1, "status": "persis"}], 4)
        baris = await conn.fetchrow("SELECT total, lulus, rencana_total, status FROM eval_runs WHERE id=$1", run_id)
        assert tuple(baris) == (1, 1, 4, "berjalan")
        await conn.execute("UPDATE eval_runs SET diperbarui_at = now() - interval '1 hour' WHERE id=$1", run_id)
        baru = await eval_job.mulai_run(pool, tenant_id, dijalankan_oleh="admin", penguji="u")
        lama = await conn.fetchrow("SELECT status, kesehatan, total FROM eval_runs WHERE id=$1", run_id)
        assert baru != run_id and tuple(lama) == ("terhenti", "tidak_sah", 1)
    _jalan(uji)


def test_state_cache_selama_lease_sama_dengan_hasil_gabung_postgres():
    """Review 3.17: state dibaca sekali per lease; salinan lokal harus identik dengan `state || patch` di DB."""
    import datetime as dt
    import json as _json

    async def uji(conn):
        percakapan, user_id, cabang = await _percakapan(conn)
        store = CoreConversationStore(conn, percakapan, user_id, cabang)
        await store.acquire_lease(330)
        await store.patch_state({"active_request": {"periods": ["2024"], "ranking": {"n": 5}}, "hapus": 1})
        await store.load_state()  # mengisi cache
        await store.patch_state({"active_request": {"periods": ["2025"]}, "hapus": None,
                                 "last_operation": {"kind": "processing", "at": dt.date(2026, 12, 3)}})
        lokal = await store.load_state()
        di_db = await conn.fetchval("SELECT state FROM vanna_conversation_states WHERE conversation_id=$1",
                                    percakapan)
        assert lokal == _json.loads(di_db)
        await store.release_lease()
    _jalan(uji)
