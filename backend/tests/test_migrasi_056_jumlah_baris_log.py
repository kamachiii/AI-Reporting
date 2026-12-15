"""Migrasi 056: kolom turunan jumlah baris tab LLM/SQL, dan jalur cepat yang memakainya."""
from pathlib import Path

MIGRASI = Path(__file__).parents[1] / "sql" / "migrations"
NAIK = MIGRASI / "056_audit_logs_jumlah_baris_log.sql"
TURUN = MIGRASI / "056_audit_logs_jumlah_baris_log_rollback.sql"


def _sql(path: Path) -> str:
    isi = "\n".join(b for b in path.read_text(encoding="utf-8").splitlines() if not b.lstrip().startswith("--"))
    return " ".join(isi.split())


def test_migrasi_menambah_dua_kolom_turunan_stored():
    sql = _sql(NAIK)
    assert sql.count("GENERATED ALWAYS AS") == 2 and sql.count(") STORED") == 2
    assert "ADD COLUMN IF NOT EXISTS jumlah_baris_llm INTEGER" in sql
    assert "ADD COLUMN IF NOT EXISTS jumlah_baris_sql INTEGER" in sql
    assert sql.count("ALTER TABLE") == 1  # satu penulisan ulang tabel untuk kedua kolom


def test_kolom_hanya_menghitung_elemen_objek_seperti_kueri_tab():
    from app.services import audit_log_turunan as svc
    sql = _sql(NAIK)
    assert "ai_json_filter->'stage_timing'->'llm_call_trace'" in sql
    assert "ai_json_filter->'sql_attempts'" in sql
    assert sql.count('strict $[*] ? (@.type() == "object")') == 2
    assert "NULLIF(btrim(generated_sql), '') IS NOT NULL" in sql
    assert svc.JALUR_ATTEMPTS.replace("al.", "") in sql


def test_rollback_hanya_menghapus_dua_kolom_itu():
    assert _sql(TURUN) == ("ALTER TABLE audit_logs DROP COLUMN IF EXISTS jumlah_baris_llm, "
                           "DROP COLUMN IF EXISTS jumlah_baris_sql;")


# ---- jalur cepat di cari_llm / cari_sql (pool palsu yang merekam SQL + parameter) ----
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
import sqlglot

from app.services import audit_log_turunan as svc

KOSONG = dict(page=1, per_page=20)
WAKTU = datetime(2026, 12, 1, 3, 0, tzinfo=timezone.utc)


@pytest.fixture
def anyio_backend():
    return "asyncio"


def _pool(total=0):
    return MagicMock(fetchval=AsyncMock(return_value=total), fetch=AsyncMock(return_value=[]))


@pytest.mark.parametrize("q,sort_by,filter_elemen,harapan", [
    (None, "created_at", False, True), ("abc", "created_at", False, False),
    (None, "durasi", False, False), (None, "created_at", True, False)])
def test_jalur_cepat_hanya_bila_tak_ada_syarat_yang_menilai_isi_elemen(q, sort_by, filter_elemen, harapan):
    assert svc.jalur_cepat(q=q, sort_by=sort_by, filter_elemen=filter_elemen) is harapan


@pytest.mark.anyio
@pytest.mark.parametrize("fungsi,kolom", [(svc.cari_sql, "jumlah_baris_sql"), (svc.cari_llm, "jumlah_baris_llm")])
async def test_total_cepat_menjumlahkan_kolom_tanpa_membuka_json(fungsi, kolom):
    pool = _pool(total=123)
    hasil = await fungsi(pool, sumber="pengguna", branch_code="TST_01", **KOSONG)
    assert hasil["total"] == 123
    total_sql, *params = pool.fetchval.call_args.args
    assert total_sql.startswith(f"SELECT COALESCE(SUM(al.{kolom}), 0) FROM audit_logs al")
    assert "COUNT(*)" not in total_sql and "ai_json_filter" not in total_sql and "jsonb_array_elements" not in total_sql
    assert "al.branch_code = $1" in total_sql and params == ["TST_01"]
    sqlglot.parse_one(total_sql.replace("$", ":p"), read="postgres")


@pytest.mark.anyio
@pytest.mark.parametrize("fungsi,kolom,urutan", [(svc.cari_sql, "jumlah_baris_sql", "b.log_id DESC, b.indeks ASC"),
                                                (svc.cari_llm, "jumlah_baris_llm", "al.id DESC, t.ord ASC")])
@pytest.mark.parametrize("arah", ["desc", "asc"])
async def test_halaman_cepat_memperluas_hanya_log_kandidat_dengan_urutan_yang_sama(fungsi, kolom, urutan, arah):
    pool = _pool()
    await fungsi(pool, page=3, per_page=20, sumber="pengguna", branch_code="TST_01", sort_dir=arah)
    sql, *params = pool.fetch.call_args.args
    tanda = arah.upper()
    kandidat = (f"WITH kandidat AS MATERIALIZED (SELECT al.* FROM audit_logs al LEFT JOIN users u ON u.id = al.user_id "
                f"WHERE al.{kolom} > 0 AND al.branch_code = $1 AND")
    assert sql.startswith(kandidat)
    assert f"ORDER BY al.created_at {tanda} NULLS LAST, al.id DESC LIMIT $4) " in sql
    assert "FROM kandidat al" in sql and "FROM audit_logs" not in sql.split("LIMIT $4)", 1)[1] and urutan in sql
    # parameter: filter, per_page, offset halaman, dan batas log kandidat = offset + per_page
    assert params == ["TST_01", 20, 40, 60]
    assert "LIMIT $2 OFFSET $3" in sql
    sqlglot.parse_one(sql.replace("$", ":p"), read="postgres")


@pytest.mark.anyio
async def test_cari_sql_cepat_menaruh_kondisi_log_hanya_di_dalam_kandidat():
    pool = _pool()
    await svc.cari_sql(pool, sumber="uji", **KOSONG)
    sql, *params = pool.fetch.call_args.args
    assert sql.count("al.kategori_log") == 2 and params == [20, 0, 20]  # klausa kelas hanya di CTE, sekali
    assert sql.count("FROM kandidat al") == 2  # kedua cabang UNION memakai CTE yang sama
    assert "= 'uji'" in sql.split("LIMIT $3) ", 1)[0] and "= 'uji'" not in sql.split("LIMIT $3) ", 1)[1]


@pytest.mark.anyio
@pytest.mark.parametrize("fungsi,kw", [
    (svc.cari_sql, dict(q="abc")), (svc.cari_sql, dict(hasil=["lolos"])), (svc.cari_sql, dict(gerbang=["intent"])),
    (svc.cari_llm, dict(q="abc")), (svc.cari_llm, dict(fase=["initial"])), (svc.cari_llm, dict(hasil=["error"])),
    (svc.cari_llm, dict(provider=["gpt"])), (svc.cari_llm, dict(sort_by="durasi"))])
async def test_syarat_isi_elemen_memakai_jalur_penuh(fungsi, kw):
    pool = _pool(total=5)
    hasil = await fungsi(pool, **KOSONG, **kw)
    assert hasil["total"] == 5
    hitung = pool.fetchval.call_args.args[0]
    assert hitung.startswith("SELECT COUNT(*) FROM") and "jumlah_baris" not in hitung
    assert "jumlah_baris" not in pool.fetch.call_args.args[0]
    assert pool.fetch.call_args.args[-2:] == (20, 0)
