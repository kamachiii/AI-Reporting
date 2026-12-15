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


def test_ekspresi_sql_membaca_kolom_nyata_bukan_json_atau_case():
    # Sejak migrasi 057 kategori dan kelas adalah kolom `audit_logs`; kecocokannya dengan `kelas_log` dibuktikan
    # oleh tes integrasi (`test_isi_kepala_sama_dengan_ekspresi_lama_pada_data_nyata` dan tes tab Aktivitas).
    assert k.ekspresi_kategori_sql("al") == "al.kategori"
    assert k.ekspresi_kelas_sql("al") == "al.kelas"
    assert k.ekspresi_kelas_sql("x") == "x.kelas" and k.ekspresi_kategori_sql() == "al.kategori"
    for sql in (k.ekspresi_kelas_sql("al"), k.ekspresi_kategori_sql("al")):
        assert "ai_json_filter" not in sql and "CASE" not in sql and "kategori_log" not in sql


def test_kelas_log_hanya_menghasilkan_nilai_sumber_dan_admin():
    nilai = {k.kelas_log(c) for c in (*k.KATEGORI_UJI, *k.KATEGORI_ADMIN, "data_query", None)}
    assert nilai == {"pengguna", "uji", "admin"}
    assert set(k.SUMBER_VALID) - {"semua"} <= nilai
    assert all(k.kelas_log(c) == "admin" for c in k.KATEGORI_ADMIN)
    assert all(k.kelas_log(c) == "uji" for c in k.KATEGORI_UJI)
