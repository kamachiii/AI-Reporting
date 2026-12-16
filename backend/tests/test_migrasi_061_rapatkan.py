"""Migrasi 061: merapatkan audit_logs (kolom kepala wajib terisi dan sah, kolom turunan 055/056 dibuang) dengan penjaga."""
import json
from pathlib import Path

import pytest

MIGRASI = Path(__file__).parents[1] / "sql" / "migrations"
NAIK = MIGRASI / "061_audit_rapatkan.sql"
TURUN = MIGRASI / "061_audit_rapatkan_rollback.sql"

KOLOM_TURUNAN = ("kategori_log", "jumlah_baris_llm", "jumlah_baris_sql")
KOLOM_WAJIB = ("kategori", "kelas", "hasil")
CEK = ("audit_logs_kelas_cek", "audit_logs_hasil_cek")


def _sql(path: Path) -> str:
    isi = "\n".join(b for b in path.read_text(encoding="utf-8").splitlines() if not b.lstrip().startswith("--"))
    return " ".join(isi.split())


def _pernyataan(path: Path) -> list[str]:
    import init_db
    return init_db.pecah_sql(init_db._read_sql_file(str(path)).replace("\r", ""))


# ---- bentuk berkas (tanpa database) ----

def test_naik_punya_penjaga_not_null_check_dan_membuang_tiga_kolom():
    sql = _sql(NAIK)
    assert sql.startswith("DO $$ DECLARE n BIGINT; BEGIN")
    assert sql.count("RAISE EXCEPTION") == 3
    for wajib in KOLOM_WAJIB:
        assert f"ALTER COLUMN {wajib} SET NOT NULL" in sql
    assert "ADD CONSTRAINT audit_logs_kelas_cek CHECK (kelas IN ('pengguna', 'uji', 'admin'))" in sql
    assert ("ADD CONSTRAINT audit_logs_hasil_cek CHECK (hasil IN ('success', 'partial', 'error', 'rejected', 'other'))"
            in sql)
    for kolom in KOLOM_TURUNAN:
        assert f"DROP COLUMN IF EXISTS {kolom}" in sql
    # provider, model, dan jalur_jawaban tetap boleh NULL
    for longgar in ("provider", "model", "jalur_jawaban"):
        assert f"ALTER COLUMN {longgar}" not in sql
    # penjaga mendahului semua perubahan skema
    assert sql.index("RAISE EXCEPTION") < sql.index("SET NOT NULL") < sql.index("ADD CONSTRAINT") < sql.index("DROP COLUMN")


def test_penjaga_membandingkan_jumlah_baris_056_dengan_baris_anak_tab_kosong():
    sql = _sql(NAIK)
    assert "FROM audit_llm_panggilan p WHERE p.audit_id = a.id AND p.tab = ''" in sql
    assert "FROM audit_sql_percobaan p WHERE p.audit_id = a.id AND p.tab = ''" in sql
    assert "a.jumlah_baris_llm IS DISTINCT FROM" in sql and "a.jumlah_baris_sql IS DISTINCT FROM" in sql


def test_rollback_memasang_kembali_ekspresi_055_056_yang_persis_sama():
    rb = _sql(TURUN)
    for lama in ("055_audit_logs_kategori_log.sql", "056_audit_logs_jumlah_baris_log.sql"):
        # setiap ekspresi GENERATED dari berkas lama muncul utuh di rollback
        sumber = _sql(MIGRASI / lama)
        mulai = sumber.index("GENERATED ALWAYS AS")
        ekspresi = sumber[mulai:].rstrip("; ")
        for potongan in ekspresi.split("ADD COLUMN IF NOT EXISTS"):
            assert " ".join(potongan.split()).rstrip(", ") in rb, potongan
    assert "DROP CONSTRAINT IF EXISTS audit_logs_kelas_cek" in rb
    assert "DROP CONSTRAINT IF EXISTS audit_logs_hasil_cek" in rb
    for wajib in KOLOM_WAJIB:
        assert f"ALTER COLUMN {wajib} DROP NOT NULL" in rb


def test_runner_memecah_naik_menjadi_empat_pernyataan_dengan_blok_penjaga_utuh():
    pernyataan = [" ".join(l for l in p.splitlines() if not l.lstrip().startswith("--")).split()
                  for p in _pernyataan(NAIK)]
    assert len(pernyataan) == 4
    awal = [p[0] for p in pernyataan]
    assert awal == ["DO", "ALTER", "ALTER", "ALTER"]
    assert pernyataan[0][-1] == "$$"          # blok DO utuh, titik koma di dalamnya tidak memecah


# ---- terhadap core PostgreSQL nyata, selalu dalam transaksi yang di-rollback ----

async def _kolom_ada(conn) -> set:
    return {r["column_name"] for r in await conn.fetch(
        "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'audit_logs'")}


async def _terapkan(conn, path: Path):
    import asyncpg
    for stmt in _pernyataan(path):
        try:
            await conn.execute(stmt)
        except asyncpg.LockNotAvailableError:  # backend dev sedang memegang audit_logs: jangan menggantung
            pytest.skip("audit_logs sedang dikunci proses lain (lock_timeout)")


async def _siapkan(conn):
    """Keadaan awal 'sebelum 061': bila core sudah memasang 061, kembalikan dulu (di transaksi yang di-rollback)."""
    await conn.execute("SET LOCAL lock_timeout = '5s'")
    if not set(KOLOM_TURUNAN) <= await _kolom_ada(conn):
        await _terapkan(conn, TURUN)


async def _cabang(conn) -> str:
    cabang = await conn.fetchval("SELECT code FROM branches ORDER BY code LIMIT 1")
    if cabang is None:
        cabang = "UJI061"
        await conn.execute("INSERT INTO companies (code, name) VALUES ($1, $1)", cabang)
        await conn.execute("INSERT INTO branches (code, name, company_code) VALUES ($1, $1, $1)", cabang)
    return cabang


async def _log(conn, *, ai_json: dict | None = None, kepala=("data_query", "pengguna", "success"),
               generated_sql: str | None = None) -> int:
    kategori, kelas, hasil = kepala
    return await conn.fetchval(
        "INSERT INTO audit_logs (branch_code, prompt_text, ai_json_filter, generated_sql, status, kategori, kelas, hasil) "
        "VALUES ($1, 'uji 061', $2::jsonb, $3, 'success', $4, $5, $6) RETURNING id",
        await _cabang(conn), json.dumps(ai_json) if ai_json is not None else None, generated_sql, kategori, kelas, hasil)


async def _ditolak(conn) -> str:
    """Terapkan 061 dan kembalikan pesan penjaga; galat harus berasal dari penjaga (RAISE EXCEPTION)."""
    import asyncpg
    try:
        async with conn.transaction():
            await _terapkan(conn, NAIK)
    except asyncpg.RaiseError as e:
        return str(e)
    raise AssertionError("penjaga seharusnya menolak migrasi 061")


@pytest.mark.integration
def test_penjaga_menolak_bila_ada_kepala_kosong():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await conn.execute("INSERT INTO audit_logs (branch_code, prompt_text) VALUES ($1, 'tanpa kepala')",
                           await _cabang(conn))
        pesan = await _ditolak(conn)
        assert "061" in pesan and "belum punya kolom kepala" in pesan and "isi_audit_log.py" in pesan
        assert set(KOLOM_TURUNAN) <= await _kolom_ada(conn)       # penolakan tidak mengubah apa pun
    _jalan(uji)


@pytest.mark.integration
@pytest.mark.parametrize("kepala", [("data_query", "aneh", "success"), ("data_query", "pengguna", "gagal-total")])
def test_penjaga_menolak_nilai_kelas_atau_hasil_di_luar_himpunan(kepala):
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await _log(conn, kepala=kepala)
        pesan = await _ditolak(conn)
        assert "di luar himpunan sah" in pesan
    _jalan(uji)


@pytest.mark.integration
@pytest.mark.parametrize("jenis", ["llm", "sql"])
def test_penjaga_menolak_bila_anak_kurang(jenis):
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        if jenis == "llm":
            await _log(conn, ai_json={"stage_timing": {"llm_call_trace": [{"phase": "agent"}]}})
        else:
            await _log(conn, ai_json={"sql_attempts": [{"sql": "SELECT 1", "ok": True}]})
        pesan = await _ditolak(conn)      # kolom 056 menghitung 1 baris, tabel anak kosong
        assert "baris anak" in pesan and "anak_kurang" in pesan
    _jalan(uji)


@pytest.mark.integration
def test_penjaga_lolos_bila_anak_sama_dan_061_menetapkan_not_null_check_dan_membuang_kolom():
    import asyncpg
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        log = await _log(conn, ai_json={"stage_timing": {"llm_call_trace": [{"phase": "agent"}]},
                                        "sql_attempts": [{"sql": "SELECT 1", "ok": True}]})
        await conn.execute("INSERT INTO audit_llm_panggilan (audit_id, tab, indeks, fase, elemen) "
                           "VALUES ($1, '', 0, 'agent', '{\"phase\": \"agent\"}'::jsonb)", log)
        await conn.execute("INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, sql, hasil, elemen) "
                           "VALUES ($1, '', 0, 'SELECT 1', 'lolos', '{\"sql\": \"SELECT 1\"}'::jsonb)", log)
        # baris fan-out (tab bertanda) tidak ikut dibandingkan dengan kolom 056
        await conn.execute("INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, sql, hasil, elemen) "
                           "VALUES ($1, 'sub_a', 0, 'SELECT 2', 'lolos', '{}'::jsonb)", log)
        await _terapkan(conn, NAIK)

        ada = await _kolom_ada(conn)
        assert not (set(KOLOM_TURUNAN) & ada)
        nullable = {r["column_name"]: r["is_nullable"] for r in await conn.fetch(
            "SELECT column_name, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'audit_logs' AND column_name = ANY($1::text[])",
            [*KOLOM_WAJIB, "provider", "model", "jalur_jawaban"])}
        assert {k: nullable[k] for k in KOLOM_WAJIB} == {k: "NO" for k in KOLOM_WAJIB}
        assert {nullable[k] for k in ("provider", "model", "jalur_jawaban")} == {"YES"}
        cek = {r["conname"]: r["pg_get_constraintdef"] for r in await conn.fetch(
            "SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conrelid = 'audit_logs'::regclass AND contype = 'c'")}
        assert set(CEK) <= set(cek)

        for kolom, nilai, galat in (("kelas", "aneh", asyncpg.CheckViolationError),
                                    ("hasil", "gagal-total", asyncpg.CheckViolationError)):
            with pytest.raises(galat):
                async with conn.transaction():
                    await conn.execute(
                        f"UPDATE audit_logs SET {kolom} = $1 WHERE id = $2", nilai, log)
        for kolom in KOLOM_WAJIB:
            with pytest.raises(asyncpg.NotNullViolationError):
                async with conn.transaction():
                    await conn.execute(f"UPDATE audit_logs SET {kolom} = NULL WHERE id = $1", log)
    _jalan(uji)


async def _sidik(conn) -> tuple:
    return tuple(await conn.fetchrow(
        "SELECT count(*) AS n, md5(string_agg(id || ':' || kategori_log || ':' || jumlah_baris_llm || ':' || "
        "jumlah_baris_sql, ',' ORDER BY id)) AS sidik FROM audit_logs"))


@pytest.mark.integration
def test_rollback_061_mengembalikan_kolom_turunan_sama_nilainya():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await _log(conn, ai_json={"category": "data_query", "sql_attempts": [{"sql": "SELECT 1"}, 5]},
                   generated_sql="SELECT 1")
        sebelum = await _sidik(conn)
        # data nyata + baris uji harus lolos penjaga: lengkapi anak untuk baris uji agar naik tidak ditolak
        log = await conn.fetchval("SELECT max(id) FROM audit_logs")
        await conn.execute("INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, sql, hasil, elemen) "
                           "VALUES ($1, '', 0, 'SELECT 1', 'lolos', '{\"sql\": \"SELECT 1\"}'::jsonb)", log)
        await _terapkan(conn, NAIK)
        assert not (set(KOLOM_TURUNAN) & await _kolom_ada(conn))
        await _terapkan(conn, TURUN)

        assert set(KOLOM_TURUNAN) <= await _kolom_ada(conn)
        assert await _sidik(conn) == sebelum
        generated = {r["column_name"]: r["is_generated"] for r in await conn.fetch(
            "SELECT column_name, is_generated FROM information_schema.columns "
            "WHERE table_name = 'audit_logs' AND column_name = ANY($1::text[])", list(KOLOM_TURUNAN))}
        assert generated == {k: "ALWAYS" for k in KOLOM_TURUNAN}
        nullable = {r["is_nullable"] for r in await conn.fetch(
            "SELECT is_nullable FROM information_schema.columns "
            "WHERE table_name = 'audit_logs' AND column_name = ANY($1::text[])", list(KOLOM_WAJIB))}
        assert nullable == {"YES"}
        assert not await conn.fetchval(
            "SELECT count(*) FROM pg_constraint WHERE conrelid = 'audit_logs'::regclass AND conname = ANY($1::text[])",
            list(CEK))
        # naik lagi setelah turun harus berhasil (siklus)
        await _terapkan(conn, NAIK)
        assert not (set(KOLOM_TURUNAN) & await _kolom_ada(conn))
    _jalan(uji)
