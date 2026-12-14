import pytest
from app.services import audit_kelas as k


@pytest.mark.parametrize("kategori,harapan", [
    *[(c, "uji") for c in k.KATEGORI_UJI],
    *[(c, "admin") for c in k.KATEGORI_ADMIN],
    ("data_query", "pengguna"), (None, "pengguna"), ("kategori_baru", "pengguna")])
def test_kelas_log_tabel(kategori, harapan):
    assert k.kelas_log(kategori) == harapan


def test_klausa_sumber_semua_tanpa_klausa():
    assert k.klausa_sumber("semua") is None


def test_klausa_sumber_pengguna_dan_uji_memakai_ekspresi_kelas():
    assert k.klausa_sumber("pengguna", "x") == f"{k.ekspresi_kelas_sql('x')} = 'pengguna'"
    assert k.klausa_sumber("uji") == f"{k.ekspresi_kelas_sql('al')} = 'uji'"


def test_pola_sumber_dan_klausa_sumber_satu_sumber_dari_sumber_valid():
    import re
    assert all(re.fullmatch(k.SUMBER_POLA, n) for n in k.SUMBER_VALID)
    assert not re.fullmatch(k.SUMBER_POLA, "semuanya") and not re.fullmatch(k.SUMBER_POLA, "")
    for n in k.SUMBER_VALID:  # setiap nilai sah diterima klausa_sumber; tidak ada nilai sah yang ditolak
        k.klausa_sumber(n)
    with pytest.raises(ValueError):
        k.klausa_sumber("admin")  # kelas admin bukan pilihan sumber


def test_klausa_sumber_tidak_valid_ditolak():
    with pytest.raises(ValueError):
        k.klausa_sumber("'; DROP TABLE x;--")


def test_ekspresi_sql_memuat_setiap_kategori_konstanta():
    sql = k.ekspresi_kelas_sql("al")
    for kategori in (*k.KATEGORI_UJI, *k.KATEGORI_ADMIN):
        assert f"'{kategori}'" in sql
    assert "al.ai_json_filter->>'category'" in sql and "'data_query'" in sql


def test_ekspresi_sql_dan_kelas_log_sepakat_per_kategori():
    sql = k.ekspresi_kelas_sql("al")
    uji_bagian = sql.split("THEN 'admin'")[1].split("THEN 'uji'")[0]
    admin_bagian = sql.split("THEN 'admin'")[0]
    assert all(f"'{c}'" in admin_bagian and k.kelas_log(c) == "admin" for c in k.KATEGORI_ADMIN)
    assert all(f"'{c}'" in uji_bagian and k.kelas_log(c) == "uji" for c in k.KATEGORI_UJI)
