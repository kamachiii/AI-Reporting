"""Migrasi 062: indeks trigram audit_logs.prompt_text untuk pencarian `q`."""
from pathlib import Path

import pytest

MIGRASI = Path(__file__).parents[1] / "sql" / "migrations"
NAIK = MIGRASI / "062_audit_indeks_prompt.sql"
TURUN = MIGRASI / "062_audit_indeks_prompt_rollback.sql"
INDEKS = "idx_audit_logs_prompt_trgm"


def _sql(path: Path) -> str:
    isi = "\n".join(b for b in path.read_text(encoding="utf-8").splitlines() if not b.lstrip().startswith("--"))
    return " ".join(isi.split())


def _pernyataan(path: Path) -> list[str]:
    import init_db
    return init_db.pecah_sql(init_db._read_sql_file(str(path)).replace("\r", ""))


def test_naik_hanya_membuat_indeks_trigram_polos_di_prompt_text():
    sql = _sql(NAIK)
    assert f"CREATE INDEX IF NOT EXISTS {INDEKS} ON audit_logs USING gin (prompt_text gin_trgm_ops)" in sql
    for terlarang in ("ALTER ", "DROP ", "UPDATE ", "INSERT ", "DELETE ", "CONCURRENTLY"):
        assert terlarang not in sql, terlarang


def test_rollback_hanya_membuang_indeks_dan_bukan_ekstensi():
    sql = _sql(TURUN)
    assert sql == f"DROP INDEX IF EXISTS {INDEKS};"


def test_pernyataan_dipecah_runner_tanpa_sisa():
    for berkas, jumlah in ((NAIK, 2), (TURUN, 1)):
        pernyataan = [" ".join(l for l in p.splitlines() if not l.lstrip().startswith("--")).split()
                      for p in _pernyataan(berkas)]
        assert len(pernyataan) == jumlah and all(p[0] in {"CREATE", "DROP"} for p in pernyataan)


async def _terapkan(conn, path: Path):
    import asyncpg
    for stmt in _pernyataan(path):
        try:
            await conn.execute(stmt)
        except asyncpg.LockNotAvailableError:  # proses lain memegang audit_logs: jangan menggantung
            pytest.skip("audit_logs sedang dikunci proses lain (lock_timeout)")


async def _indeks(conn):
    return await conn.fetchrow(
        "SELECT am.amname AS metode, (SELECT array_agg(a.attname::text) FROM pg_attribute a "
        "WHERE a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)) AS kolom, oc.opcname AS opclass "
        "FROM pg_index i JOIN pg_class ic ON ic.oid = i.indexrelid JOIN pg_am am ON am.oid = ic.relam "
        "JOIN pg_opclass oc ON oc.oid = i.indclass[0] WHERE ic.relname = $1", INDEKS)


@pytest.mark.integration
def test_062_membuat_indeks_dipakai_kueri_q_baru_lalu_rollback_membuangnya():
    from tests.test_fase1_integrasi import _jalan
    from app.services.audit_log_filter import IndeksQ, susun_filter_dasar
    from unittest.mock import MagicMock

    async def uji(conn):
        await conn.execute("SET LOCAL lock_timeout = '5s'")
        await _terapkan(conn, TURUN)                      # keadaan awal bersih (di-rollback bersama transaksi)
        assert await _indeks(conn) is None
        await _terapkan(conn, NAIK)
        ada = await _indeks(conn)
        assert (ada["metode"], list(ada["kolom"]), ada["opclass"]) == ("gin", ["prompt_text"], "gin_trgm_ops")
        await _terapkan(conn, NAIK)                       # idempoten
        # kueri `q` yang dihasilkan kode memakai indeks itu (seqscan dimatikan: bukti bisa dipakai, bukan selera planner)
        dasar = await susun_filter_dasar(
            MagicMock(), alias="al", user_alias="u", company_code=None, branch_codes=None, branch_code=None,
            bounds=None, parsed_from=None, parsed_to=None, q="penjualan", indeks_q=IndeksQ(kunci="al.id"))
        await conn.execute("SET LOCAL enable_seqscan = off")
        rencana = "\n".join(r[0] for r in await conn.fetch(
            f"EXPLAIN SELECT count(*) FROM audit_logs al WHERE {dasar.where[0]}", *dasar.params))
        assert INDEKS in rencana, rencana
        await _terapkan(conn, TURUN)
        assert await _indeks(conn) is None
        await _terapkan(conn, TURUN)                      # rollback idempoten
        await _terapkan(conn, NAIK)                       # siklus naik-turun-naik
        assert await _indeks(conn) is not None
    _jalan(uji)
