"""Migrasi 057: kolom kepala audit_logs (NULL, tanpa default) dan tabel audit_tindakan_admin (tahap perluas)."""
from pathlib import Path

import pytest

MIGRASI = Path(__file__).parents[1] / "sql" / "migrations"
NAIK = MIGRASI / "057_audit_kepala_tindakan_admin.sql"
TURUN = MIGRASI / "057_audit_kepala_tindakan_admin_rollback.sql"

KOLOM_KEPALA = ("kategori", "kelas", "provider", "model", "jalur_jawaban", "hasil")
INDEKS = ("idx_audit_logs_kelas_created", "idx_audit_logs_kategori_created", "idx_audit_logs_provider",
          "idx_audit_tindakan_admin_aksi")


def _sql(path: Path) -> str:
    isi = "\n".join(b for b in path.read_text(encoding="utf-8").splitlines() if not b.lstrip().startswith("--"))
    return " ".join(isi.split())


def _pernyataan(path: Path) -> list[str]:
    import init_db
    return init_db.pecah_sql(init_db._read_sql_file(str(path)).replace("\r", ""))


# ---- bentuk berkas (tanpa database) ----

def test_naik_hanya_menambah_kolom_null_tanpa_default_dan_tanpa_check():
    sql = _sql(NAIK)
    for kolom in KOLOM_KEPALA:
        assert f"ADD COLUMN IF NOT EXISTS {kolom} TEXT" in sql
    assert sql.count("ALTER TABLE audit_logs") == 1
    # tahap perluas: tidak ada penulisan ulang tabel dan tidak ada batasan yang menolak kode lama
    for terlarang in ("DEFAULT", "SET NOT NULL", "GENERATED", "CHECK", "UPDATE "):
        assert terlarang not in sql.split("CREATE TABLE", 1)[0], terlarang
    assert "audit_id INTEGER PRIMARY KEY REFERENCES audit_logs(id) ON DELETE CASCADE" in sql
    assert "aksi TEXT NOT NULL" in sql and "objek TEXT" in sql


def test_naik_membuat_empat_indeks_yang_diminta():
    sql = _sql(NAIK)
    assert "CREATE INDEX IF NOT EXISTS idx_audit_logs_kelas_created ON audit_logs (kelas, created_at DESC)" in sql
    assert "CREATE INDEX IF NOT EXISTS idx_audit_logs_kategori_created ON audit_logs (kategori, created_at DESC)" in sql
    assert "CREATE INDEX IF NOT EXISTS idx_audit_logs_provider ON audit_logs (provider) WHERE provider IS NOT NULL" in sql
    assert "CREATE INDEX IF NOT EXISTS idx_audit_tindakan_admin_aksi ON audit_tindakan_admin (aksi)" in sql


def test_rollback_membuang_semuanya_dan_tabel_anak_lebih_dulu():
    sql = _sql(TURUN)
    assert sql.index("DROP TABLE IF EXISTS audit_tindakan_admin") < sql.index("ALTER TABLE audit_logs")
    for indeks in INDEKS:
        assert f"DROP INDEX IF EXISTS {indeks}" in sql
    for kolom in KOLOM_KEPALA:
        assert f"DROP COLUMN IF EXISTS {kolom}" in sql
    assert sql.count("ALTER TABLE") == 1


def test_pernyataan_dipecah_runner_tanpa_sisa():
    for berkas in (NAIK, TURUN):
        pernyataan = [" ".join(l for l in p.splitlines() if not l.lstrip().startswith("--")).split()
                      for p in _pernyataan(berkas)]
        assert pernyataan and all(p[0] in {"ALTER", "CREATE", "DROP"} for p in pernyataan)
        assert len(pernyataan) == 6  # naik: ALTER, CREATE TABLE, 4 indeks; turun: 4 DROP INDEX, DROP TABLE, ALTER


# ---- terhadap core PostgreSQL nyata, selalu dalam transaksi yang di-rollback ----

async def _kolom(conn) -> dict:
    return {r["column_name"]: r for r in await conn.fetch(
        "SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns "
        "WHERE table_name = 'audit_logs'")}


async def _ada_tabel(conn) -> bool:
    return bool(await conn.fetchval("SELECT to_regclass('public.audit_tindakan_admin') IS NOT NULL"))


async def _indeks(conn) -> set:
    return {r["indexname"] for r in await conn.fetch(
        "SELECT indexname FROM pg_indexes WHERE tablename IN ('audit_logs', 'audit_tindakan_admin')")}


async def _terapkan(conn, path: Path):
    for stmt in _pernyataan(path):
        await conn.execute(stmt)


async def _siapkan(conn):
    """Keadaan awal bersih: lepaskan 057 bila core sudah memasangnya (semua dalam transaksi yang di-rollback)."""
    if (await _kolom(conn)).get("kelas") is not None or await _ada_tabel(conn):
        await _terapkan(conn, TURUN)


@pytest.mark.integration
def test_057_menambah_kolom_null_dan_tabel():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        sebelum = await _kolom(conn)
        assert not set(KOLOM_KEPALA) & set(sebelum) and not await _ada_tabel(conn)
        await _terapkan(conn, NAIK)
        sesudah = await _kolom(conn)
        for kolom in KOLOM_KEPALA:
            assert sesudah[kolom]["data_type"] == "text" and sesudah[kolom]["is_nullable"] == "YES"
            assert sesudah[kolom]["column_default"] is None
        # kolom lama tidak berubah bentuk
        for nama, lama in sebelum.items():
            assert dict(sesudah[nama]) == dict(lama), nama
        assert not await conn.fetchval(
            "SELECT count(*) FROM pg_constraint WHERE conrelid = 'audit_logs'::regclass AND contype = 'c' "
            "AND pg_get_constraintdef(oid) ~ '(kategori|kelas|provider|model|jalur_jawaban|hasil)'")
        # tabel tindakan admin
        tabel = {r["column_name"]: r for r in await conn.fetch(
            "SELECT column_name, data_type, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'audit_tindakan_admin'")}
        assert set(tabel) == {"audit_id", "aksi", "objek"}
        assert tabel["audit_id"]["data_type"] == "integer" and tabel["audit_id"]["is_nullable"] == "NO"
        assert tabel["aksi"]["data_type"] == "text" and tabel["aksi"]["is_nullable"] == "NO"
        assert tabel["objek"]["data_type"] == "text" and tabel["objek"]["is_nullable"] == "YES"
        assert await conn.fetchval(
            "SELECT count(*) FROM pg_constraint WHERE conrelid = 'audit_tindakan_admin'::regclass AND contype = 'p'") == 1
        fk = await conn.fetchrow(
            "SELECT confrelid::regclass::text AS induk, confdeltype::text AS confdeltype FROM pg_constraint "
            "WHERE conrelid = 'audit_tindakan_admin'::regclass AND contype = 'f'")
        assert fk["induk"] == "audit_logs" and fk["confdeltype"] == "c"  # ON DELETE CASCADE
        assert set(INDEKS) <= await _indeks(conn)
        parsial = await conn.fetchval("SELECT indexdef FROM pg_indexes WHERE indexname = 'idx_audit_logs_provider'")
        assert "WHERE (provider IS NOT NULL)" in parsial
        # penjaga: kode lama (INSERT tanpa kolom baru) tetap jalan, kolom baru NULL, tindakan admin ikut terhapus
        cabang = await conn.fetchval("SELECT code FROM branches ORDER BY code LIMIT 1")
        if cabang is None:
            cabang = "UJI057"
            await conn.execute("INSERT INTO companies (code, name) VALUES ($1, $1)", cabang)
            await conn.execute("INSERT INTO branches (code, name, company_code) VALUES ($1, $1, $1)", cabang)
        baru = await conn.fetchval("INSERT INTO audit_logs (branch_code, prompt_text) VALUES ($1, 'uji 057') RETURNING id", cabang)
        kepala = await conn.fetchrow(
            "SELECT kategori, kelas, provider, model, jalur_jawaban, hasil FROM audit_logs WHERE id = $1", baru)
        assert all(v is None for v in kepala.values())
        await conn.execute("INSERT INTO audit_tindakan_admin (audit_id, aksi, objek) VALUES ($1, 'uji', 'x')", baru)
        await conn.execute("DELETE FROM audit_logs WHERE id = $1", baru)
        assert await conn.fetchval("SELECT count(*) FROM audit_tindakan_admin WHERE audit_id = $1", baru) == 0
    _jalan(uji)


@pytest.mark.integration
def test_057_tidak_menulis_ulang_data_lama():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        hash_lama = ("SELECT md5(COALESCE(string_agg(md5((to_jsonb(al) - 'kategori' - 'kelas' - 'provider' - 'model' "
                     "- 'jalur_jawaban' - 'hasil')::text), '' ORDER BY al.id), '')) FROM audit_logs al")
        jumlah = await conn.fetchval("SELECT count(*) FROM audit_logs")
        isi = await conn.fetchval(hash_lama)
        berkas = await conn.fetchval("SELECT pg_relation_filenode('audit_logs')")
        await _terapkan(conn, NAIK)
        # ADD COLUMN tanpa default hanya mengubah katalog: filenode tabel sama (tidak ditulis ulang)
        assert await conn.fetchval("SELECT pg_relation_filenode('audit_logs')") == berkas
        assert await conn.fetchval("SELECT count(*) FROM audit_logs") == jumlah
        # isi kolom lama tak berubah (hash baris tanpa enam kolom baru sama dengan sebelum migrasi)
        assert await conn.fetchval(hash_lama) == isi
        assert await conn.fetchval(
            "SELECT count(*) FROM audit_logs WHERE kategori IS NOT NULL OR kelas IS NOT NULL OR provider IS NOT NULL "
            "OR model IS NOT NULL OR jalur_jawaban IS NOT NULL OR hasil IS NOT NULL") == 0
    _jalan(uji)


@pytest.mark.integration
def test_rollback_057_membuang_semuanya():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        awal = await _kolom(conn)
        indeks_awal = await _indeks(conn)
        await _terapkan(conn, NAIK)
        await _terapkan(conn, TURUN)
        assert await _kolom(conn) == awal
        assert not await _ada_tabel(conn)
        assert await _indeks(conn) == indeks_awal
        assert not set(INDEKS) & await _indeks(conn)
    _jalan(uji)


@pytest.mark.integration
def test_siklus_naik_turun_naik():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await _terapkan(conn, NAIK)
        await _terapkan(conn, TURUN)
        await _terapkan(conn, NAIK)
        assert set(KOLOM_KEPALA) <= set(await _kolom(conn)) and await _ada_tabel(conn)
        assert set(INDEKS) <= await _indeks(conn)
        await _terapkan(conn, NAIK)  # idempoten: diterapkan dua kali tidak gagal
        await _terapkan(conn, TURUN)
        await _terapkan(conn, TURUN)  # rollback juga idempoten
        assert not set(KOLOM_KEPALA) & set(await _kolom(conn)) and not await _ada_tabel(conn)
    _jalan(uji)
