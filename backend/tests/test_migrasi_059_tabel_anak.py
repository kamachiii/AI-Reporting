"""Migrasi 059: tabel anak audit_llm_panggilan dan audit_sql_percobaan (tahap perluas B2, tabel baru saja)."""
from pathlib import Path

import pytest

MIGRASI = Path(__file__).parents[1] / "sql" / "migrations"
NAIK = MIGRASI / "059_audit_tabel_anak.sql"
TURUN = MIGRASI / "059_audit_tabel_anak_rollback.sql"

TABEL = ("audit_llm_panggilan", "audit_sql_percobaan")
INDEKS = ("idx_audit_llm_panggilan_fase", "idx_audit_llm_panggilan_hasil", "idx_audit_llm_panggilan_durasi",
          "idx_audit_llm_panggilan_provider_model_trgm", "idx_audit_sql_percobaan_hasil",
          "idx_audit_sql_percobaan_gate", "idx_audit_sql_percobaan_sql_trgm")

# (tipe information_schema, nullable, default)
KUNCI = {"audit_id": ("integer", "NO", None), "tab": ("text", "NO", "''::text"), "indeks": ("integer", "NO", None)}
KOLOM_LLM = {
    **KUNCI,
    "fase": ("text", "YES", None), "hasil": ("text", "YES", None), "provider_model": ("text", "YES", None),
    "durasi_ms": ("numeric", "YES", None), "token_prompt": ("bigint", "YES", None),
    "token_completion": ("bigint", "YES", None), "token_cached": ("bigint", "YES", None),
    "token_total": ("bigint", "YES", None), "elemen": ("jsonb", "NO", None),
}
KOLOM_SQL = {
    **KUNCI,
    "sql": ("text", "YES", None), "final_sql": ("text", "YES", None), "gate": ("text", "YES", None),
    "hasil": ("text", "NO", None), "alasan": ("text", "YES", None),
    "meta": ("boolean", "NO", "false"), "duplikat": ("boolean", "NO", "false"), "tunggal": ("boolean", "NO", "false"),
    "elemen": ("jsonb", "NO", None),
}
KOLOM = {"audit_llm_panggilan": KOLOM_LLM, "audit_sql_percobaan": KOLOM_SQL}


def _sql(path: Path) -> str:
    isi = "\n".join(b for b in path.read_text(encoding="utf-8").splitlines() if not b.lstrip().startswith("--"))
    return " ".join(isi.split())


def _pernyataan(path: Path) -> list[str]:
    import init_db
    return init_db.pecah_sql(init_db._read_sql_file(str(path)).replace("\r", ""))


# ---- bentuk berkas (tanpa database) ----

def test_naik_hanya_membuat_objek_baru_dan_tidak_menyentuh_audit_logs():
    sql = _sql(NAIK)
    assert "CREATE EXTENSION IF NOT EXISTS pg_trgm" in sql
    for tabel in TABEL:
        assert f"CREATE TABLE IF NOT EXISTS {tabel} (" in sql
    # tahap perluas: tidak ada ALTER/DROP/UPDATE/INSERT; audit_logs hanya muncul sebagai target FK
    for terlarang in ("ALTER ", "DROP ", "UPDATE ", "INSERT ", "DELETE FROM"):
        assert terlarang not in sql, terlarang
    assert sql.count("REFERENCES audit_logs(id) ON DELETE CASCADE") == 2
    assert sql.count("PRIMARY KEY (audit_id, tab, indeks)") == 2


def test_naik_mendefinisikan_kolom_persis_seperti_rancangan():
    sql = _sql(NAIK)
    for fragmen in (
        "audit_id INTEGER NOT NULL REFERENCES audit_logs(id) ON DELETE CASCADE",
        "tab TEXT NOT NULL DEFAULT ''", "indeks INTEGER NOT NULL",
        "fase TEXT", "provider_model TEXT", "durasi_ms NUMERIC", "token_prompt BIGINT",
        "token_completion BIGINT", "token_cached BIGINT", "token_total BIGINT", "elemen JSONB NOT NULL",
        "sql TEXT", "final_sql TEXT", "gate TEXT", "hasil TEXT NOT NULL", "alasan TEXT",
        "meta BOOLEAN NOT NULL DEFAULT false", "duplikat BOOLEAN NOT NULL DEFAULT false",
        "tunggal BOOLEAN NOT NULL DEFAULT false",
    ):
        assert fragmen in sql, fragmen


def test_naik_membuat_tujuh_indeks_yang_diminta():
    sql = _sql(NAIK)
    assert "CREATE INDEX IF NOT EXISTS idx_audit_llm_panggilan_fase ON audit_llm_panggilan (fase)" in sql
    assert "CREATE INDEX IF NOT EXISTS idx_audit_llm_panggilan_hasil ON audit_llm_panggilan (hasil)" in sql
    assert "CREATE INDEX IF NOT EXISTS idx_audit_llm_panggilan_durasi ON audit_llm_panggilan (durasi_ms)" in sql
    assert ("CREATE INDEX IF NOT EXISTS idx_audit_llm_panggilan_provider_model_trgm ON audit_llm_panggilan "
            "USING gin (provider_model gin_trgm_ops)") in sql
    assert "CREATE INDEX IF NOT EXISTS idx_audit_sql_percobaan_hasil ON audit_sql_percobaan (hasil)" in sql
    assert "CREATE INDEX IF NOT EXISTS idx_audit_sql_percobaan_gate ON audit_sql_percobaan (gate)" in sql
    assert ("CREATE INDEX IF NOT EXISTS idx_audit_sql_percobaan_sql_trgm ON audit_sql_percobaan "
            "USING gin (sql gin_trgm_ops)") in sql


def test_rollback_membuang_tabel_dan_indeks_tetapi_bukan_ekstensi():
    sql = _sql(TURUN)
    for tabel in TABEL:
        assert f"DROP TABLE IF EXISTS {tabel}" in sql
    for indeks in INDEKS:
        assert f"DROP INDEX IF EXISTS {indeks}" in sql
        # indeks dibuang eksplisit lebih dulu dari tabelnya (seperti 057)
        assert sql.index(f"DROP INDEX IF EXISTS {indeks}") < sql.index("DROP TABLE IF EXISTS")
    assert "EXTENSION" not in sql.upper() and "ALTER" not in sql.upper()


def test_pernyataan_dipecah_runner_tanpa_sisa():
    for berkas, jumlah in ((NAIK, 10), (TURUN, 9)):  # naik: EXTENSION + 2 tabel + 7 indeks; turun: 7 indeks + 2 tabel
        pernyataan = [" ".join(l for l in p.splitlines() if not l.lstrip().startswith("--")).split()
                      for p in _pernyataan(berkas)]
        assert pernyataan and all(p[0] in {"CREATE", "DROP"} for p in pernyataan)
        assert len(pernyataan) == jumlah


# ---- terhadap core PostgreSQL nyata, selalu dalam transaksi yang di-rollback ----

async def _kolom(conn, tabel: str) -> dict:
    return {r["column_name"]: (r["data_type"], r["is_nullable"], r["column_default"]) for r in await conn.fetch(
        "SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns "
        "WHERE table_schema = 'public' AND table_name = $1", tabel)}


async def _ada_tabel(conn, tabel: str) -> bool:
    return bool(await conn.fetchval("SELECT to_regclass($1) IS NOT NULL", f"public.{tabel}"))


async def _indeks(conn) -> set:
    return {r["indexname"] for r in await conn.fetch(
        "SELECT indexname FROM pg_indexes WHERE tablename = ANY($1::text[])", list(TABEL))}


async def _ada_ekstensi(conn) -> bool:
    return bool(await conn.fetchval("SELECT count(*) FROM pg_extension WHERE extname = 'pg_trgm'"))


async def _terapkan(conn, path: Path):
    for stmt in _pernyataan(path):
        await conn.execute(stmt)


async def _siapkan(conn):
    """Keadaan awal bersih: lepaskan 059 bila core sudah memasangnya (semua dalam transaksi yang di-rollback)."""
    if await _ada_tabel(conn, TABEL[0]) or await _ada_tabel(conn, TABEL[1]):
        await _terapkan(conn, TURUN)


async def _cabang(conn) -> str:
    cabang = await conn.fetchval("SELECT code FROM branches ORDER BY code LIMIT 1")
    if cabang is None:
        cabang = "UJI059"
        await conn.execute("INSERT INTO companies (code, name) VALUES ($1, $1)", cabang)
        await conn.execute("INSERT INTO branches (code, name, company_code) VALUES ($1, $1, $1)", cabang)
    return cabang


@pytest.mark.integration
def test_059_membuat_tabel_kolom_pk_fk_dan_indeks():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        assert not await _ada_tabel(conn, TABEL[0]) and not await _ada_tabel(conn, TABEL[1])
        await _terapkan(conn, NAIK)
        for tabel in TABEL:
            assert await _kolom(conn, tabel) == KOLOM[tabel], tabel
            pk = await conn.fetchval(
                "SELECT array_agg(a.attname::text ORDER BY k.ord) FROM pg_constraint c "
                "CROSS JOIN LATERAL unnest(c.conkey) WITH ORDINALITY AS k(attnum, ord) "
                "JOIN pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = k.attnum "
                "WHERE c.conrelid = $1::regclass AND c.contype = 'p'", tabel)
            assert pk == ["audit_id", "tab", "indeks"], tabel
            fk = await conn.fetch(
                "SELECT confrelid::regclass::text AS induk, confdeltype::text AS hapus, "
                "(SELECT array_agg(attname::text) FROM pg_attribute WHERE attrelid = conrelid AND attnum = ANY(conkey)) AS kolom "
                "FROM pg_constraint WHERE conrelid = $1::regclass AND contype = 'f'", tabel)
            assert len(fk) == 1 and fk[0]["induk"] == "audit_logs" and fk[0]["hapus"] == "c", tabel  # ON DELETE CASCADE
            assert fk[0]["kolom"] == ["audit_id"], tabel
        assert set(INDEKS) <= await _indeks(conn)
        assert await _ada_ekstensi(conn)
    _jalan(uji)


@pytest.mark.integration
def test_059_indeks_btree_dan_gin_trigram_di_kolom_yang_benar():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await _terapkan(conn, NAIK)
        rows = await conn.fetch(
            "SELECT ic.relname AS indeks, t.relname AS tabel, am.amname AS metode, "
            "array_agg(a.attname::text ORDER BY k.ord) AS kolom, array_agg(oc.opcname::text ORDER BY k.ord) AS opclass "
            "FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid JOIN pg_class t ON t.oid = i.indrelid "
            "JOIN pg_am am ON am.oid = ic.relam "
            "CROSS JOIN LATERAL unnest(i.indkey::int2[]) WITH ORDINALITY AS k(attnum, ord) "
            "JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum "
            "JOIN pg_opclass oc ON oc.oid = i.indclass[k.ord - 1] "
            "WHERE ic.relname = ANY($1::text[]) GROUP BY 1, 2, 3", list(INDEKS))
        ada = {r["indeks"]: r for r in rows}
        assert set(ada) == set(INDEKS)
        btree = {"idx_audit_llm_panggilan_fase": ("audit_llm_panggilan", "fase"),
                 "idx_audit_llm_panggilan_hasil": ("audit_llm_panggilan", "hasil"),
                 "idx_audit_llm_panggilan_durasi": ("audit_llm_panggilan", "durasi_ms"),
                 "idx_audit_sql_percobaan_hasil": ("audit_sql_percobaan", "hasil"),
                 "idx_audit_sql_percobaan_gate": ("audit_sql_percobaan", "gate")}
        for nama, (tabel, kolom) in btree.items():
            r = ada[nama]
            assert (r["tabel"], r["metode"], list(r["kolom"])) == (tabel, "btree", [kolom]), nama
        gin = {"idx_audit_llm_panggilan_provider_model_trgm": ("audit_llm_panggilan", "provider_model"),
               "idx_audit_sql_percobaan_sql_trgm": ("audit_sql_percobaan", "sql")}
        for nama, (tabel, kolom) in gin.items():
            r = ada[nama]
            assert (r["tabel"], r["metode"], list(r["kolom"]), list(r["opclass"])) == \
                (tabel, "gin", [kolom], ["gin_trgm_ops"]), nama
    _jalan(uji)


@pytest.mark.integration
def test_cascade_menghapus_anak_saat_log_dihapus():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await _terapkan(conn, NAIK)
        cabang = await _cabang(conn)
        log = await conn.fetchval("INSERT INTO audit_logs (branch_code, prompt_text, kategori, kelas, hasil) VALUES ($1, 'uji 059', 'data_query', 'pengguna', 'success') RETURNING id", cabang)
        lain = await conn.fetchval("INSERT INTO audit_logs (branch_code, prompt_text, kategori, kelas, hasil) VALUES ($1, 'uji 059 lain', 'data_query', 'pengguna', 'success') RETURNING id", cabang)
        for ke in (log, lain):
            await conn.execute(
                "INSERT INTO audit_llm_panggilan (audit_id, tab, indeks, fase, hasil, provider_model, durasi_ms, "
                "token_prompt, token_completion, token_cached, token_total, elemen) "
                "VALUES ($1, '', 0, 'planner', 'ok', 'openai/gpt-x', 12.5, 10, 20, 0, 30, '{\"a\": 1}'::jsonb), "
                "($1, 'tabel_a', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, NULL, '{}'::jsonb)", ke)
            await conn.execute(
                "INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, sql, final_sql, gate, hasil, alasan, elemen) "
                "VALUES ($1, '', 0, 'SELECT 1', 'SELECT 1', 'makna', 'lolos', NULL, '{}'::jsonb), "
                "($1, '', 1, 'SELECT 2', NULL, NULL, 'gagal_eksekusi', 'galat', '{}'::jsonb)", ke)
        # default kolom: tab '' dan tiga bendera false
        bendera = await conn.fetchrow(
            "SELECT meta, duplikat, tunggal FROM audit_sql_percobaan WHERE audit_id = $1 AND indeks = 0", log)
        assert tuple(bendera.values()) == (False, False, False)
        assert await conn.fetchval("SELECT count(*) FROM audit_llm_panggilan WHERE audit_id = $1", log) == 2
        assert await conn.fetchval("SELECT count(*) FROM audit_sql_percobaan WHERE audit_id = $1", log) == 2
        await conn.execute("DELETE FROM audit_logs WHERE id = $1", log)
        assert await conn.fetchval("SELECT count(*) FROM audit_llm_panggilan WHERE audit_id = $1", log) == 0
        assert await conn.fetchval("SELECT count(*) FROM audit_sql_percobaan WHERE audit_id = $1", log) == 0
        # baris anak log lain tidak ikut terhapus
        assert await conn.fetchval("SELECT count(*) FROM audit_llm_panggilan WHERE audit_id = $1", lain) == 2
        assert await conn.fetchval("SELECT count(*) FROM audit_sql_percobaan WHERE audit_id = $1", lain) == 2
    _jalan(uji)


@pytest.mark.integration
def test_pk_menolak_duplikat_dan_fk_menolak_induk_tidak_ada():
    import asyncpg
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await _terapkan(conn, NAIK)
        cabang = await _cabang(conn)
        log = await conn.fetchval("INSERT INTO audit_logs (branch_code, prompt_text, kategori, kelas, hasil) VALUES ($1, 'uji 059', 'data_query', 'pengguna', 'success') RETURNING id", cabang)
        sisip = "INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, hasil, elemen) VALUES ($1, '', 0, 'lolos', '{}'::jsonb)"
        await conn.execute(sisip, log)
        for galat, args in ((asyncpg.UniqueViolationError, (log,)), (asyncpg.ForeignKeyViolationError, (-1,))):
            await conn.execute("SAVEPOINT s")
            with pytest.raises(galat):
                await conn.execute(sisip, *args)
            await conn.execute("ROLLBACK TO SAVEPOINT s")
    _jalan(uji)


@pytest.mark.integration
def test_pencarian_trigram_ilike_berjalan_di_kolom_provider_model_dan_sql():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await _terapkan(conn, NAIK)
        cabang = await _cabang(conn)
        log = await conn.fetchval("INSERT INTO audit_logs (branch_code, prompt_text, kategori, kelas, hasil) VALUES ($1, 'uji 059', 'data_query', 'pengguna', 'success') RETURNING id", cabang)
        await conn.execute(
            "INSERT INTO audit_llm_panggilan (audit_id, tab, indeks, provider_model, elemen) "
            "VALUES ($1, '', 0, 'Anthropic/Claude-Sonnet', '{}'::jsonb)", log)
        await conn.execute(
            "INSERT INTO audit_sql_percobaan (audit_id, tab, indeks, sql, hasil, elemen) "
            "VALUES ($1, '', 0, 'SELECT total FROM Penjualan', 'lolos', '{}'::jsonb)", log)
        assert await conn.fetchval(
            "SELECT count(*) FROM audit_llm_panggilan WHERE audit_id = $1 AND provider_model ILIKE '%claude%'", log) == 1
        assert await conn.fetchval(
            "SELECT count(*) FROM audit_sql_percobaan WHERE audit_id = $1 AND sql ILIKE '%penjualan%'", log) == 1
        assert await conn.fetchval(
            "SELECT count(*) FROM audit_sql_percobaan WHERE audit_id = $1 AND sql ILIKE '%tidak ada%'", log) == 0
    _jalan(uji)


@pytest.mark.integration
def test_059_tidak_mengubah_audit_logs():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        kolom = ("SELECT column_name, data_type, is_nullable, column_default FROM information_schema.columns "
                 "WHERE table_name = 'audit_logs' ORDER BY ordinal_position")
        indeks = "SELECT indexname, indexdef FROM pg_indexes WHERE tablename = 'audit_logs' ORDER BY indexname"
        awal = ([tuple(r) for r in await conn.fetch(kolom)], [tuple(r) for r in await conn.fetch(indeks)],
                await conn.fetchval("SELECT pg_relation_filenode('audit_logs')"),
                await conn.fetchval("SELECT count(*) FROM audit_logs"))
        await _terapkan(conn, NAIK)
        assert ([tuple(r) for r in await conn.fetch(kolom)], [tuple(r) for r in await conn.fetch(indeks)],
                await conn.fetchval("SELECT pg_relation_filenode('audit_logs')"),
                await conn.fetchval("SELECT count(*) FROM audit_logs")) == awal
    _jalan(uji)


@pytest.mark.integration
def test_rollback_059_membuang_tabel_dan_indeks_dan_membiarkan_ekstensi():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        indeks_awal = await _indeks(conn)
        await _terapkan(conn, NAIK)
        assert set(INDEKS) <= await _indeks(conn)
        await _terapkan(conn, TURUN)
        assert not await _ada_tabel(conn, TABEL[0]) and not await _ada_tabel(conn, TABEL[1])
        assert await _indeks(conn) == indeks_awal
        assert not set(INDEKS) & await _indeks(conn)
        assert await _ada_ekstensi(conn)  # pg_trgm tetap terpasang
    _jalan(uji)


@pytest.mark.integration
def test_siklus_naik_turun_naik():
    from tests.test_fase1_integrasi import _jalan

    async def uji(conn):
        await _siapkan(conn)
        await _terapkan(conn, NAIK)
        await _terapkan(conn, TURUN)
        await _terapkan(conn, NAIK)
        assert all([await _ada_tabel(conn, t) for t in TABEL])
        assert set(INDEKS) <= await _indeks(conn)
        await _terapkan(conn, NAIK)  # idempoten: diterapkan dua kali tidak gagal
        await _terapkan(conn, TURUN)
        await _terapkan(conn, TURUN)  # rollback juga idempoten
        assert not any([await _ada_tabel(conn, t) for t in TABEL])
    _jalan(uji)
