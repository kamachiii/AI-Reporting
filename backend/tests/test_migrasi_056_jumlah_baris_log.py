"""Migrasi 056: kolom turunan jumlah baris tab LLM/SQL.

Kolom ini tidak lagi dibaca tab (jalur cepat dihapus saat tab membaca tabel anak) dan dibuang migrasi 061; isinya
masih dipakai tes ekuivalensi di `test_audit_log_turunan_integrasi.py`."""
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
    sql = _sql(NAIK)
    assert "ai_json_filter->'stage_timing'->'llm_call_trace'" in sql
    assert "ai_json_filter->'sql_attempts'" in sql
    assert sql.count('strict $[*] ? (@.type() == "object")') == 2
    assert "NULLIF(btrim(generated_sql), '') IS NOT NULL" in sql


def test_rollback_hanya_menghapus_dua_kolom_itu():
    assert _sql(TURUN) == ("ALTER TABLE audit_logs DROP COLUMN IF EXISTS jumlah_baris_llm, "
                           "DROP COLUMN IF EXISTS jumlah_baris_sql;")
