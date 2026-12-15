"""Migrasi 055: kolom turunan `audit_logs.kategori_log` dan pemakaiannya oleh ekspresi kategori/kelas."""
from pathlib import Path

from app.services import audit_kelas as k

MIGRASI = Path(__file__).parents[1] / "sql" / "migrations"
NAIK = MIGRASI / "055_audit_logs_kategori_log.sql"
TURUN = MIGRASI / "055_audit_logs_kategori_log_rollback.sql"
# Ekspresi kategori yang dulu ditulis inline di setiap kueri; kolom harus bermakna sama persis.
EKSPRESI_LAMA = "COALESCE(ai_json_filter->>'category', ai_json_filter->>'mode', 'data_query')"


def _sql(path: Path) -> str:
    return "\n".join(b for b in path.read_text(encoding="utf-8").splitlines() if not b.lstrip().startswith("--"))


def test_migrasi_menambah_kolom_turunan_dengan_ekspresi_kategori_lama():
    sql = " ".join(_sql(NAIK).split())
    assert "ALTER TABLE audit_logs ADD COLUMN IF NOT EXISTS kategori_log TEXT" in sql
    assert f"GENERATED ALWAYS AS ({EKSPRESI_LAMA}) STORED" in sql


def test_rollback_hanya_menghapus_kolom_itu():
    assert " ".join(_sql(TURUN).split()) == "ALTER TABLE audit_logs DROP COLUMN IF EXISTS kategori_log;"


def test_ekspresi_kategori_membaca_kolom_bukan_json():
    # Sejak Task 5 (migrasi 057) pembaca membaca kolom nyata `kategori`/`kelas`; `kategori_log` (055) tidak lagi
    # dibaca kode aplikasi dan dibuang oleh migrasi 060.
    assert k.ekspresi_kategori_sql("al") == "al.kategori"
    assert k.ekspresi_kategori_sql("x") == "x.kategori"
    assert "ai_json_filter" not in k.ekspresi_kelas_sql("al") and "kategori_log" not in k.ekspresi_kelas_sql("al")


def test_klausa_sumber_tidak_membuka_json():
    for sumber in ("pengguna", "uji"):
        assert "ai_json_filter" not in k.klausa_sumber(sumber, "al")
