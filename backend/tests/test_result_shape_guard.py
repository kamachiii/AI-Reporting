from app.services.result_shape_guard import (
    append_result_shape_instruction,
    requested_group_dimensions,
    requested_comparison_years,
    requested_annual_monthly_contract,
    validate_vanna_result_shape,
    validate_requested_result_shape,
    unavailable_result_dimensions,
)
import pytest


@pytest.mark.parametrize("question", [
    "kasih dalam bentuk perbulan",
    "kasih perbulan dong",
    "per bulan saja ya",
    "kasih saya dalam bentuk per bulan.. bukan per tahun",
    "loh kok malah tiap tahun? saya maunya per bulan dalam tahun 2024",
])
def test_grain_followup_dan_koreksi_tidak_meminta_dimensi_yang_ditolak(question):
    assert requested_group_dimensions(question) == ["month"]
    assert requested_annual_monthly_contract(question)[0] == "monthly"


@pytest.mark.parametrize("predicate", [
    "p.tanggal >= CAST('2024-01-01' AS DATE) AND p.tanggal < CAST('2025-01-01' AS DATE)",
    "p.tanggal >= '2024-01-01'::date AND p.tanggal < '2025-01-01'::date",
    "DATE '2024-01-01' <= p.tanggal AND DATE '2025-01-01' > p.tanggal",
    "(p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01')",
])
def test_batas_tahun_menerima_cast_dan_urutan_predikat_setara(predicate):
    sql = ("SELECT DATE_TRUNC('month', p.tanggal) AS bulan, COUNT(*) AS jumlah "
           f"FROM untt_penjualan p WHERE {predicate} GROUP BY 1")
    assert validate_vanna_result_shape(sql, "penjualan 2024 per bulan") is None


@pytest.mark.parametrize("predicate", [
    "w.tanggal >= TIMESTAMP '2025-01-01 00:00:00' AND w.tanggal < TIMESTAMP '2026-01-01 00:00:00'",
    "w.tanggal >= '2025-01-01 00:00:00' AND w.tanggal < '2026-01-01 00:00:00'",
    "w.tanggal >= '2025-01-01T00:00:00' AND w.tanggal < '2026-01-01T00:00:00.000'",
])
def test_batas_tahun_menerima_timestamp_tengah_malam_setara_tanggal(predicate):
    # Audit 15288: rentang sah ditolak karena '2026-01-01 00:00:00' > '2026-01-01'
    # pada perbandingan teks, lalu AI harus mengulang SQL (3 panggilan, 16 dtk).
    sql = f"SELECT COUNT(DISTINCT w.nomor) AS jumlah_wo FROM srvt_wo w WHERE w.batal = false AND {predicate}"
    assert validate_vanna_result_shape(sql, "Berapa jumlah work order servis tahun 2025?") is None


@pytest.mark.parametrize("predicate", [
    "w.tanggal >= '2025-01-01' AND w.tanggal < '2026-01-02 00:00:00'",
    "w.tanggal >= '2025-01-01' AND w.tanggal < '2026-01-01 12:00:00'",
    "w.tanggal >= '2025-01-01' AND w.tanggal < '2026-01-01 00:00:01'",
    "w.tanggal >= '2024-01-01 00:00:00' AND w.tanggal < '2026-01-01 00:00:00'",
    "w.tanggal >= '2025-01-01 00:00:00' OR w.tanggal < '2026-01-01 00:00:00'",
])
def test_batas_tahun_timestamp_yang_melebar_tetap_ditolak(predicate):
    sql = f"SELECT COUNT(DISTINCT w.nomor) AS jumlah_wo FROM srvt_wo w WHERE w.batal = false AND {predicate}"
    assert "tahun 2025" in validate_vanna_result_shape(sql, "Berapa jumlah work order servis tahun 2025?")


@pytest.mark.parametrize("predicate", [
    "p.tanggal >= '2024-01-01' OR p.tanggal < '2025-01-01'",
    "p.tanggal >= '2024-01-01' AND p.tanggal_lain < '2025-01-01'",
    "(p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01') OR TRUE",
    "p.tanggal >= '2023-01-01' AND p.tanggal < '2025-01-01'",
])
def test_batas_tahun_tidak_menerima_scope_melebar_atau_kolom_berbeda(predicate):
    sql = ("SELECT DATE_TRUNC('month', p.tanggal) AS bulan, COUNT(*) AS jumlah "
           f"FROM untt_penjualan p WHERE {predicate} GROUP BY 1")
    assert "tahun 2024" in validate_vanna_result_shape(sql, "penjualan 2024 per bulan")


def test_cakupan_seluruh_periode_tidak_boleh_mewarisi_tahun_domain_lain():
    sql = ("SELECT DATE_TRUNC('month', w.tanggal) AS bulan, COUNT(*) AS kunjungan "
           "FROM srvt_wo w WHERE EXISTS (SELECT 1 FROM srvt_wodetail d "
           "WHERE d.nomor_wo=w.nomor AND d.nama_tasklist ILIKE '% 15.000%') "
           "AND EXTRACT(YEAR FROM w.tanggal)=2024 GROUP BY 1")
    assert "seluruh periode" in validate_vanna_result_shape(
        sql, "servis 15000km per bulan; seluruh periode")
    assert validate_vanna_result_shape(
        sql.replace(" AND EXTRACT(YEAR FROM w.tanggal)=2024", ""),
        "servis 15000km per bulan; seluruh periode") is None


def test_dimensi_bulan_ditelusuri_ke_tanggal_cte_meski_alias_bln():
    sql = ("WITH kunjungan AS (SELECT DATE_TRUNC('month', w.tanggal) AS bln, "
           "COUNT(*) AS jumlah FROM srvt_wo w WHERE EXTRACT(YEAR FROM w.tanggal)=2024 "
           "GROUP BY 1) SELECT TO_CHAR(k.bln, 'YYYY-MM') AS month, k.jumlah "
           "FROM kunjungan k ORDER BY 1")
    assert validate_vanna_result_shape(sql, "servis 2024 per bulan") is None
    fake = sql.replace("DATE_TRUNC('month', w.tanggal)", "COUNT(*)")
    assert validate_vanna_result_shape(fake, "servis 2024 per bulan") is not None


def test_to_char_tanggal_adalah_dimensi_bulan_tapi_count_tanggal_bukan():
    sql = ("SELECT TO_CHAR(w.tanggal, 'YYYY-MM') AS month, COUNT(*) AS kunjungan "
           "FROM srvt_wo w GROUP BY 1")
    assert validate_vanna_result_shape(sql, "servis per bulan; seluruh periode") is None
    assert validate_vanna_result_shape(
        "SELECT COUNT(DATE_TRUNC('month', w.tanggal)) AS month FROM srvt_wo w",
        "servis per bulan") is not None


def test_mengambil_dimensi_kategoris_dan_waktu_dari_bentuk_bahasa_umum():
    assert requested_group_dimensions(
        "laporan penjualan 2024 berdasarkan warna dan model mobil"
    ) == ["warna", "model"]
    assert requested_group_dimensions("tren transaksi per bulan") == ["month"]
    assert requested_group_dimensions("laporan servis per mekanik") == ["mekanik"]
    assert requested_group_dimensions("tren penjualan per tahun") == ["year"]
    assert requested_group_dimensions("top 5 model mobil terlaris") == ["model"]
    assert requested_group_dimensions("daftar pelanggan terbanyak") == ["customer"]


def test_ukuran_peringkat_bukan_dimensi_walau_tidak_ada_di_katalog():
    """Pengukur peringkat yang tidak dikenal tetap harus diperlakukan ukuran.

    "3 pelanggan teratas berdasarkan piutang" dulu menghasilkan dimensi
    'piutang', lalu query yang benar (GROUP BY pelanggan, SUM piutang) ditolak
    karena tidak mengelompokkan per piutang — dimensi yang tidak ada di skema.
    Daftar kata ukuran yang ditulis tangan tidak akan pernah lengkap, jadi yang
    dipakai bentuk kalimatnya: pada kalimat peringkat, frasa setelah
    "berdasarkan/menurut" adalah ukuran, kecuali dimensi yang dikenal katalog
    atau frasa struktural (tanggal, periode, nama, kode, wilayah).
    """
    for kalimat in (
        "tampilkan 3 pelanggan teratas berdasarkan piutang",
        "tampilkan 3 pelanggan teratas berdasarkan sisa piutang",
        "5 pelanggan teratas berdasarkan tunggakan",
    ):
        assert requested_group_dimensions(kalimat) == ["customer"], kalimat
        assert "piutang" not in requested_group_dimensions(kalimat), kalimat


def test_query_benar_peringkat_piutang_tidak_lagi_ditolak():
    """Bug produksi: query yang benar ditolak karena 'piutang' dianggap dimensi.

    Diukur dari hasil sebenarnya, bukan dari daftar dimensi: query yang
    mengelompokkan per pelanggan dan mengurutkan SUM piutang harus lolos,
    sedangkan query yang mengabaikan nama pelanggan tetap ditolak.
    """
    pertanyaan = "tampilkan 3 pelanggan teratas berdasarkan piutang"
    # Bentuk SQL yang benar-benar ditolak produksi: pelanggan dikelompokkan,
    # piutang dijumlahkan, lalu diperingkat. Nama tabel mengikuti skema nyata
    # (glbm_customer.nomor -> untt_piutang.nomor_customer).
    benar = ("SELECT c.nomor AS kode_customer, c.nama AS nama_customer, "
             "SUM(p.nilaipiutang) AS total_piutang "
             "FROM untt_piutang p JOIN glbm_customer c ON c.nomor = p.nomor_customer "
             "GROUP BY c.nomor, c.nama ORDER BY total_piutang DESC LIMIT 3")
    salah = ("SELECT SUM(p.nilaipiutang) AS total_piutang FROM untt_piutang p")
    assert validate_vanna_result_shape(benar, pertanyaan) is None
    assert validate_vanna_result_shape(salah, pertanyaan) is not None


def test_dimensi_kenal_katalog_tetap_dimensi_pada_kalimat_peringkat():
    assert requested_group_dimensions("top 5 model berdasarkan omzet") == ["model"]
    assert requested_group_dimensions("3 salesman teratas berdasarkan jumlah transaksi") == ["salesman"]
    assert requested_group_dimensions("5 cabang teratas berdasarkan piutang") == ["dealer"]


def test_laporan_tahun_dengan_dimensi_tidak_diubah_menjadi_rincian_bulanan():
    assert requested_annual_monthly_contract(
        "hasil analitik penjualan 2024 per model") is None
    # Sejak 14 Des 2026 (rancangan bagian 30) rincian bulanan hanya wajib bila pengguna memintanya.
    assert requested_annual_monthly_contract("hasil analitik penjualan 2024") is None
    assert requested_annual_monthly_contract("hasil analitik penjualan 2024 per bulan") == ("monthly", "2024")


def test_prompt_kontrak_menyebut_batas_tahun_tanpa_mengarang_tahun_pembanding():
    prompt_tahun = append_result_shape_instruction(
        "laporan penjualan", "hasil analitik penjualan 2025")
    prompt_multi_tahun = append_result_shape_instruction(
        "bandingkan", "bandingkan penjualan 2024 vs 2025")
    prompt_tahun_lalu = append_result_shape_instruction(
        "bandingkan", "bandingkan penjualan 2025 vs tahun sebelumnya")

    assert "2025-01-01" in prompt_tahun
    assert "2026-01-01" in prompt_tahun
    assert "2024-01-01" not in prompt_multi_tahun
    assert "2026-01-01" not in prompt_tahun_lalu


def test_rentang_mulai_tahun_tidak_disempitkan_menjadi_satu_tahun():
    question = "laporan penjualan dari tahun 2025 hingga sekarang"

    assert requested_annual_monthly_contract(question) is None
    prompt = append_result_shape_instruction("laporan", question)
    assert prompt.startswith("laporan")
    assert 'range_from_year' in prompt
    assert 'REQUIRED RESULT SHAPE' not in prompt
    assert validate_requested_result_shape(
        "SELECT SUM(p.hjakhir) AS omzet FROM untt_penjualan p", question) is None


def test_permintaan_laporan_dan_rincian_tidak_dipaksa_bulanan_kecuali_bulan_disebut():
    # Sejak 14 Des 2026 (rancangan bagian 30) rincian bulanan hanya wajib bila pengguna memintanya.
    for tanya in ("rincian penjualan 2025", "rincikan penjualan tahun 2025", "laporan penjualan",
                  "berapa total penjualan 2025", "bagaimana penjualan 2025", "hasil penjualan 2025",
                  "mau tahu penjualan 2025", "bagaimana total penjualan 2025"):
        assert requested_annual_monthly_contract(tanya) is None, tanya
    assert requested_annual_monthly_contract(
        "penjualan 2025 dari bulan ke bulan") == ("monthly", "2025")
    assert requested_annual_monthly_contract("laporan penjualan bulanan") == ("monthly", None)

    total = ("SELECT SUM(p.hjakhir) AS omzet FROM untt_penjualan p "
             "WHERE p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01'")
    for tanya in ("rincian penjualan 2025", "berapa total penjualan 2025", "bagaimana penjualan 2025"):
        assert validate_vanna_result_shape(total, tanya) is None, tanya
    assert "dimensi 'month'" in validate_vanna_result_shape(
        total, "rincian penjualan 2025 per bulan")
    assert "dimensi bulan" in validate_vanna_result_shape(total, "penjualan 2025 dari bulan ke bulan")


def test_laporan_tidak_mendapat_rincian_bulanan_default_tetapi_bulan_eksplisit_wajib():
    total_tahunan = (
        "SELECT COUNT(*) AS unit_terjual, SUM(p.hjakhir) AS total_omzet "
        "FROM untt_penjualan p WHERE p.tanggal >= '2024-01-01' "
        "AND p.tanggal < '2025-01-01'"
    )
    pertanyaan_laporan = "berikan laporan perbandingan penjualan mobil"

    # Sejak 14 Des 2026 (rancangan bagian 30) rincian bulanan hanya wajib bila pengguna memintanya.
    assert validate_vanna_result_shape(total_tahunan, pertanyaan_laporan) is None
    alasan_bulan = validate_vanna_result_shape(
        total_tahunan, pertanyaan_laporan + "; per bulan")
    assert "dimensi" in alasan_bulan and "month" in alasan_bulan


def test_perintah_tampilkan_penjualan_menghasilkan_record_dan_bukan_total():
    question = "tampilkan data penjualan tahun 2025"
    question_dengan_jumlah = "lihat 10 penjualan tahun 2025"
    total = (
        "SELECT SUM(p.hjakhir) AS omzet FROM untt_penjualan p "
        "WHERE p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01'"
    )
    records_500 = (
        "SELECT p.nomor, p.tanggal, p.hjakhir FROM untt_penjualan p "
        "WHERE p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01' LIMIT 500"
    )
    records_10 = records_500.replace("LIMIT 500", "LIMIT 10")

    assert "baris record" in validate_requested_result_shape(total, question)
    assert validate_requested_result_shape(records_500, question) is None
    assert validate_requested_result_shape(records_10, question_dengan_jumlah) is None


def test_tampilkan_penjualan_tahun_tanpa_permintaan_record_menerima_bentuk_waktu_pilihan_model():
    question = "tampilkan penjualan 2025 termasuk yang batal"
    total = (
        "SELECT SUM(p.hjakhir) AS omzet FROM untt_penjualan p "
        "WHERE p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01'"
    )
    satu_agregat_tahunan = (
        "SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, "
        "SUM(p.hjakhir) AS omzet FROM untt_penjualan p "
        "WHERE p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01' "
        "GROUP BY 1"
    )
    bulanan = (
        "SELECT DATE_TRUNC('month', p.tanggal)::date AS bulan, "
        "SUM(p.hjakhir) AS omzet FROM untt_penjualan p "
        "WHERE p.tanggal >= '2025-01-01' AND p.tanggal < '2026-01-01' "
        "GROUP BY 1 ORDER BY 1"
    )

    # Sejak 14 Des 2026 (rancangan bagian 30) rincian bulanan hanya wajib bila pengguna memintanya.
    assert requested_annual_monthly_contract(question) is None
    assert validate_vanna_result_shape(total, question) is None
    assert validate_vanna_result_shape(satu_agregat_tahunan, question) is None
    assert validate_vanna_result_shape(total, question + " per bulan") is not None
    assert validate_vanna_result_shape(bulanan, question) is None


def test_perintah_daftar_dan_jumlah_baris_eksplisit_meminta_record():
    for question in (
        "daftar penjualan 2025",
        "lihat 10 penjualan 2025",
        "tampilkan 10 transaksi penjualan 2025",
    ):
        assert requested_annual_monthly_contract(question) is None
        assert "baris record" in validate_requested_result_shape(
            "SELECT COUNT(*) FROM untt_penjualan", question)


def test_perbandingan_tahun_tidak_boleh_dilebur_menjadi_total_gabungan():
    question = "bandingkan penjualan 2023 vs 2024"
    total_gabungan = (
        "SELECT SUM(p.hjakhir) AS total_omzet FROM untt_penjualan p "
        "WHERE p.tanggal >= '2023-01-01' AND p.tanggal < '2025-01-01'"
    )
    per_tahun = (
        "SELECT EXTRACT(YEAR FROM p.tanggal)::int AS tahun, "
        "SUM(p.hjakhir) AS total_omzet FROM untt_penjualan p "
        "WHERE p.tanggal >= '2023-01-01' AND p.tanggal < '2025-01-01' "
        "GROUP BY 1 ORDER BY 1"
    )
    kolom_terpisah = (
        "SELECT SUM(p.hjakhir) FILTER (WHERE p.tanggal >= '2023-01-01' "
        "AND p.tanggal < '2024-01-01') AS total_omzet_2023, "
        "SUM(p.hjakhir) FILTER (WHERE p.tanggal >= '2024-01-01' "
        "AND p.tanggal < '2025-01-01') AS total_omzet_2024 "
        "FROM untt_penjualan p"
    )
    alias_tahun_tanpa_filter_periode = (
        "SELECT SUM(p.hjakhir) AS omzet_2023, SUM(p.hjakhir) AS omzet_2024 "
        "FROM untt_penjualan p WHERE p.tanggal >= '2023-01-01' "
        "AND p.tanggal < '2025-01-01'"
    )

    assert requested_comparison_years(question) == ["2023", "2024"]
    assert "perbandingan" in validate_requested_result_shape(
        total_gabungan, question)
    assert validate_requested_result_shape(per_tahun, question) is None
    assert validate_requested_result_shape(kolom_terpisah, question) is None
    assert "perbandingan" in validate_requested_result_shape(
        alias_tahun_tanpa_filter_periode, question)


def test_dimensi_dalam_scalar_subquery_tidak_mengesahkan_total_terluar():
    question = "laporan unit per warna"
    sql = (
        "SELECT (SELECT d.warna FROM untt_datakendaraan d "
        "GROUP BY d.warna LIMIT 1) AS warna, COUNT(*) AS jumlah_unit "
        "FROM untt_datakendaraan"
    )

    assert "dimensi 'warna'" in validate_requested_result_shape(sql, question)


def test_union_harus_mempertahankan_dimensi_di_semua_cabang_hasil():
    sql = (
        "SELECT d.warna AS warna, COUNT(*) AS jumlah FROM untt_datakendaraan d "
        "GROUP BY d.warna UNION ALL "
        "SELECT 'semua' AS warna, COUNT(*) AS jumlah FROM untt_datakendaraan"
    )

    assert "mengelompokkan metrik" in validate_requested_result_shape(
        sql, "laporan unit per warna")


def test_cte_yang_sudah_dikelompokkan_boleh_dibungkus_select_luar():
    sql = (
        "WITH per_warna AS (SELECT d.warna AS warna, COUNT(*) AS jumlah_unit "
        "FROM untt_datakendaraan d GROUP BY d.warna) "
        "SELECT warna, jumlah_unit FROM per_warna ORDER BY jumlah_unit DESC"
    )
    sql_bulanan = (
        "WITH per_bulan AS (SELECT DATE_TRUNC('month', p.tanggal)::date AS bulan, "
        "SUM(p.hjakhir) AS omzet FROM untt_penjualan p GROUP BY 1) "
        "SELECT bulan, omzet FROM per_bulan ORDER BY bulan"
    )

    assert validate_requested_result_shape(sql, "laporan unit per warna") is None
    assert validate_vanna_result_shape(sql_bulanan, "laporan penjualan") is None


def test_tampilkan_semua_penjualan_meminta_baris_transaksi_bukan_total():
    question = "tampilkan semua penjualan 2024"
    total = (
        "SELECT SUM(p.hjakhir) AS omzet FROM untt_penjualan p "
        "WHERE p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01'"
    )
    records = (
        "SELECT p.nomor, p.tanggal, p.hjakhir FROM untt_penjualan p "
        "WHERE p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01' LIMIT 500"
    )

    assert "baris record" in validate_requested_result_shape(total, question)
    assert validate_requested_result_shape(records, question) is None


def test_prompt_kontrak_menjelaskan_rincian_bulanan_yang_diminta_dan_perbandingan_tahun():
    report_prompt = append_result_shape_instruction(
        "Tulis SQL.", "rincian penjualan 2025 per bulan")
    assert "month" not in append_result_shape_instruction("Tulis SQL.", "rincian penjualan 2025").split(
        "Konteks permintaan internal")[1].split("}")[-1].lower()  # tanpa "per bulan" tidak ada arahan bulanan
    comparison_prompt = append_result_shape_instruction(
        "Tulis SQL.", "bandingkan penjualan 2023 vs 2024")

    assert "by calendar month within year 2025" in report_prompt
    assert "do not collapse the period to one total" in report_prompt
    assert "2023, 2024" in comparison_prompt
    assert "one combined total" in comparison_prompt


def test_sql_per_model_lolos_dan_agregat_total_ditolak_sebelum_dieksekusi():
    sql_model = (
        "SELECT t.nama AS tipe_mobil, COUNT(*) AS unit_terjual "
        "FROM untt_penjualan p "
        "JOIN untt_datakendaraan d ON p.norangka = d.norangka "
        "JOIN untm_tipe t ON d.kode_tipe = t.kode "
        "WHERE p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01' "
        "GROUP BY t.nama"
    )
    sql_total = (
        "SELECT COUNT(*) AS unit_terjual FROM untt_penjualan p "
        "WHERE p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01'"
    )
    question = "laporan penjualan 2024 per model"

    assert validate_requested_result_shape(sql_model, question) is None
    reason = validate_vanna_result_shape(sql_total, question)
    assert reason is not None
    assert "dimensi 'model'" in reason


def test_kontrak_mekanik_customer_dan_dimensi_baru_memerlukan_group_yang_tepat():
    sql_mekanik = (
        "SELECT d.kode_mekanik AS mekanik, COUNT(DISTINCT w.nomor) AS jumlah_wo "
        "FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01' "
        "GROUP BY d.kode_mekanik"
    )
    sql_customer = (
        "SELECT c.nama AS nama_customer, COUNT(p.nomor) AS jumlah_transaksi "
        "FROM glbm_customer c "
        "JOIN untt_pesanankendaraan s ON s.nomor_customer = c.nomor "
        "JOIN untt_penjualan p ON p.nomor_pesanan = s.nomor "
        "GROUP BY c.nama"
    )
    sql_warna = (
        "SELECT d.warna AS warna, COUNT(*) AS jumlah_unit "
        "FROM untt_datakendaraan d GROUP BY d.warna"
    )
    assert validate_requested_result_shape(
        sql_mekanik, "laporan servis 2024 per teknisi") is None
    assert validate_requested_result_shape(
        sql_customer, "laporan penjualan per pelanggan") is None
    assert validate_requested_result_shape(
        sql_warna, "laporan unit berdasarkan warna") is None


def test_alias_dimensi_tidak_mengesahkan_kolom_bisnis_yang_salah():
    sql_foreman_dilabeli_mekanik = (
        "SELECT w.nama_foreman AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvt_wo w GROUP BY w.nama_foreman"
    )
    sql_kode_mekanik_faktur = (
        "SELECT f.kode_mechanic AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvt_faktur f GROUP BY f.kode_mechanic"
    )
    sql_master_mekanik_tanpa_kunci = (
        "SELECT m.nama AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvm_mechanic m GROUP BY m.nama"
    )
    sql_master_mekanik_dengan_kunci = (
        "SELECT m.kode AS kode_mekanik, m.nama AS nama_mekanik, "
        "COUNT(*) AS jumlah_servis FROM srvm_mechanic m "
        "GROUP BY m.kode, m.nama"
    )
    sql_mekanik_dari_rincian_faktur = (
        "SELECT d.kode_mechanic AS mekanik, COUNT(DISTINCT f.nomor_wo) "
        "AS jumlah_servis FROM srvt_faktur f "
        "JOIN srvt_fakturdetail d ON d.nomor_faktur=f.nomor "
        "GROUP BY d.kode_mechanic"
    )
    sql_nama_dari_master_foreman = (
        "SELECT f.nama AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvm_foreman f GROUP BY f.nama"
    )

    assert "dimensi 'mekanik'" in validate_requested_result_shape(
        sql_foreman_dilabeli_mekanik, "laporan servis per mekanik")
    assert validate_requested_result_shape(
        sql_kode_mekanik_faktur, "laporan servis per mekanik") is None
    assert "kode mekanik" in validate_requested_result_shape(
        sql_master_mekanik_tanpa_kunci, "daftar mekanik")
    assert validate_requested_result_shape(
        sql_master_mekanik_dengan_kunci, "daftar mekanik") is None
    assert validate_requested_result_shape(
        sql_mekanik_dari_rincian_faktur, "laporan servis per mekanik") is None
    assert "dimensi 'mekanik'" in validate_requested_result_shape(
        sql_nama_dari_master_foreman, "daftar mekanik")


def test_master_mekanik_mencegah_grup_terpecah_oleh_variasi_nama_transaksi():
    sql = (
        "SELECT m.kode AS kode_mekanik, m.nama AS nama_mekanik, "
        "COUNT(DISTINCT f.nomor_wo) AS jumlah_servis "
        "FROM srvt_fakturdetail d JOIN srvt_faktur f ON d.nomor_faktur=f.nomor "
        "LEFT JOIN srvm_mechanic m ON m.kode=d.kode_mechanic "
        "GROUP BY m.kode, m.nama, d.nama_mechanic"
    )

    reason = validate_requested_result_shape(
        sql, "laporan servis per mekanik tahun 2025")

    assert reason is not None
    assert "variasi nama" in reason
    assert "transaction-detail mechanic names" in append_result_shape_instruction(
        "Buat laporan.", "laporan servis per mekanik tahun 2025")


def test_dimensi_harus_dikelompokkan_dan_tahun_tidak_boleh_melebar_via_or():
    sql_tidak_dikelompokkan = (
        "SELECT d.warna AS warna, COUNT(*) AS jumlah_unit "
        "FROM untt_datakendaraan d"
    )
    sql_filter_or = (
        "SELECT d.warna AS warna, COUNT(*) AS jumlah_unit "
        "FROM untt_datakendaraan d "
        "WHERE d.tanggal >= '2024-01-01' OR d.tanggal < '2025-01-01' "
        "GROUP BY d.warna"
    )
    sql_year_cast = (
        "SELECT d.kode_mechanic AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvt_faktur f JOIN srvt_fakturdetail d "
        "ON d.nomor_faktur = f.nomor WHERE "
        "CAST(EXTRACT(YEAR FROM f.tanggal) AS INT) = 2024 "
        "GROUP BY d.kode_mechanic"
    )
    sql_year_date_part = (
        "SELECT d.kode_mechanic AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvt_faktur f JOIN srvt_fakturdetail d "
        "ON d.nomor_faktur=f.nomor AND DATE_PART('year', f.tanggal)=2024 "
        "GROUP BY d.kode_mechanic"
    )
    assert "mengelompokkan" in validate_requested_result_shape(
        sql_tidak_dikelompokkan, "jumlah unit 2024 per warna")
    assert "tahun 2024" in validate_requested_result_shape(
        sql_filter_or, "jumlah unit 2024 per warna")
    assert validate_requested_result_shape(
        sql_year_cast, "laporan servis 2024 per mekanik") is None
    assert validate_requested_result_shape(
        sql_year_date_part, "laporan servis 2024 per mekanik") is None


def test_tahun_wajib_membatasi_tanggal_wo_pada_total_servis():
    question = "jumlah kunjungan servis 15000 km tahun 2024"
    sql_tanpa_filter = (
        "SELECT COUNT(DISTINCT w.nomor) AS jumlah_kunjungan "
        "FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "WHERE d.nama_tasklist ILIKE '%15.000%'"
    )
    sql_filter_salah = (
        "SELECT COUNT(DISTINCT w.nomor) AS jumlah_kunjungan "
        "FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "WHERE EXTRACT(YEAR FROM d.tanggal) = 2024 "
        "AND d.nama_tasklist ILIKE '%15.000%'"
    )
    sql_filter_wo = (
        "SELECT COUNT(DISTINCT w.nomor) AS jumlah_kunjungan "
        "FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01' "
        "AND d.nama_tasklist ILIKE '%15.000%'"
    )

    assert "tanggal WO" in validate_requested_result_shape(sql_tanpa_filter, question)
    assert "tanggal WO" in validate_requested_result_shape(sql_filter_salah, question)
    assert validate_requested_result_shape(sql_filter_wo, question) is None


def test_tahun_servis_membatasi_setiap_sumber_tanggal_yang_dipakai():
    question = "laporan servis dan omzet faktur tahun 2024"
    sql_filter_faktur_saja = (
        "SELECT COUNT(DISTINCT w.nomor) AS jumlah_kunjungan, "
        "COUNT(DISTINCT f.nomor) AS jumlah_faktur "
        "FROM srvt_wo w LEFT JOIN srvt_faktur f ON f.nomor_wo = w.nomor "
        "WHERE EXTRACT(YEAR FROM f.tanggal) = 2024"
    )
    sql_filter_keduanya = (
        "SELECT COUNT(DISTINCT w.nomor) AS jumlah_kunjungan, "
        "COUNT(DISTINCT f.nomor) AS jumlah_faktur "
        "FROM srvt_wo w LEFT JOIN srvt_faktur f ON f.nomor_wo = w.nomor "
        "WHERE EXTRACT(YEAR FROM w.tanggal) = 2024 "
        "AND EXTRACT(YEAR FROM f.tanggal) = 2024"
    )

    assert "tanggal WO" in validate_requested_result_shape(
        sql_filter_faktur_saja, question)
    assert validate_requested_result_shape(sql_filter_keduanya, question) is None


def test_seluruh_periode_tidak_dibatasi_dan_query_tanpa_tahun_tetap_netral():
    sql_tanpa_filter = "SELECT COUNT(*) AS jumlah FROM srvt_wo w"
    sql_dibatasi = (
        "SELECT COUNT(*) AS jumlah FROM srvt_wo w "
        "WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'"
    )

    assert validate_requested_result_shape(
        sql_tanpa_filter, "jumlah kunjungan servis seluruh periode") is None
    assert "seluruh periode" in validate_requested_result_shape(
        sql_dibatasi, "jumlah kunjungan servis seluruh periode")
    assert validate_requested_result_shape(
        sql_tanpa_filter, "jumlah kunjungan servis") is None


def test_total_eksplisit_tetap_diizinkan_bila_tidak_meminta_dimensi():
    sql_total = (
        "SELECT COUNT(*) AS jumlah FROM untt_penjualan p "
        "WHERE p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01'"
    )
    assert validate_requested_result_shape(
        sql_total, "berapa total penjualan 2024") is None
    assert validate_vanna_result_shape(
        "berapa total penjualan tahun 2024", sql_total) is None


def test_permintaan_daftar_transaksi_menolak_total_tapi_menerima_record():
    question = "daftar transaksi servis tahun 2025"
    sql_total = (
        "SELECT COUNT(*) AS jumlah_transaksi FROM srvt_wo w "
        "WHERE EXTRACT(YEAR FROM w.tanggal) = 2025"
    )
    sql_rows = (
        "SELECT w.nomor, w.tanggal, w.total FROM srvt_wo w "
        "WHERE EXTRACT(YEAR FROM w.tanggal) = 2025 LIMIT 500"
    )
    sql_rows_with_total = (
        "SELECT w.nomor, w.tanggal, COUNT(*) OVER() AS total_baris "
        "FROM srvt_wo w WHERE EXTRACT(YEAR FROM w.tanggal) = 2025 LIMIT 500"
    )
    sql_rows_under_cap = (
        "SELECT w.nomor, w.tanggal FROM srvt_wo w "
        "WHERE EXTRACT(YEAR FROM w.tanggal) = 2025 LIMIT 200"
    )

    assert "baris record" in validate_requested_result_shape(sql_total, question)
    assert validate_requested_result_shape(sql_rows, question) is None
    assert validate_requested_result_shape(sql_rows_with_total, question) is None
    assert "LIMIT di bawah batas sistem 500" in validate_requested_result_shape(
        sql_rows_under_cap, question)
    assert validate_requested_result_shape(
        sql_rows_under_cap, "daftar 200 transaksi servis tahun 2025") is None
    assert "Return source row identifiers" in append_result_shape_instruction(
        question, question)
    assert "arbitrary LIMIT below 500" in append_result_shape_instruction(
        question, question)


def test_daftar_pelanggan_terbanyak_tetap_boleh_diurutkan_dengan_agregat():
    sql = (
        "SELECT c.nama AS pelanggan, COUNT(*) AS jumlah_transaksi "
        "FROM glbm_customer c JOIN untt_penjualan p "
        "ON p.nomor_customer = c.nomor GROUP BY c.nama "
        "ORDER BY jumlah_transaksi DESC LIMIT 10"
    )

    assert validate_requested_result_shape(
        sql, "daftar 10 pelanggan terbanyak") is None


def test_group_kosong_tidak_dianggap_rincian_per_mekanik():
    sql = (
        "SELECT CASE WHEN d.kode_mekanik IS NULL THEN 'NULL' "
        "WHEN TRIM(d.kode_mekanik) = '' THEN 'KOSONG' "
        "ELSE d.kode_mekanik END AS mekanik, "
        "COUNT(DISTINCT w.nomor) AS jumlah_servis "
        "FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "GROUP BY CASE WHEN d.kode_mekanik IS NULL THEN 'NULL' "
        "WHEN TRIM(d.kode_mekanik) = '' THEN 'KOSONG' "
        "ELSE d.kode_mekanik END"
    )
    question = "laporan jumlah servis per mekanik tahun 2025"

    assert unavailable_result_dimensions(
        sql, question, ["mekanik", "jumlah_servis"],
        [{"mekanik": "NULL", "jumlah_servis": 12391}],
    ) == ["mekanik"]
    assert unavailable_result_dimensions(
        sql, question, ["mekanik", "jumlah_servis"],
        [{"mekanik": "M001", "jumlah_servis": 150}],
    ) == []

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract


# --- Kontrak ukuran ranking: pemeriksaan hanya bila pengguna menyebut ukuran ---
# Bug yang dijaga: model mengisi ranking.basis sendiri untuk "5 work order
# terbaru", lalu query yang benar ditolak berulang ("Ukuran ranking tidak
# sesuai"). Pemeriksaan harus mengikuti kata pengguna, bukan isian model.

SQL_URUT_UANG = ("SELECT c.nama,SUM(f.grandtotal) AS total FROM srvt_faktur f "
                 "JOIN crm_pelanggan c ON c.id=f.pelanggan_id GROUP BY c.nama "
                 "ORDER BY total DESC LIMIT 5")
SQL_URUT_JUMLAH = ("SELECT c.nama,COUNT(*) AS n FROM srvt_faktur f "
                   "JOIN crm_pelanggan c ON c.id=f.pelanggan_id GROUP BY c.nama "
                   "ORDER BY n DESC LIMIT 5")


def test_ukuran_tidak_diperiksa_bila_pengguna_tidak_menyebut_ukuran():
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import structured_scope_error
    q = "tampilkan 5 work order servis terbaru"
    spec = request_context(q, q)
    # Model boleh mengisi basis; kata pengguna yang menentukan.
    spec["ranking"]["basis"] = "money"
    assert structured_scope_error(SQL_URUT_JUMLAH, spec) is None


def test_ukuran_nominal_ditolak_bila_pengguna_meminta_jumlah():
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import structured_scope_error
    q = "top 5 pelanggan servis berdasarkan jumlah faktur"
    spec = request_context(q, q)
    assert structured_scope_error(SQL_URUT_JUMLAH, spec) is None
    assert structured_scope_error(SQL_URUT_UANG, spec)


def test_ukuran_jumlah_ditolak_bila_pengguna_meminta_nominal():
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import structured_scope_error
    q = "top 5 pelanggan berdasarkan nilai faktur servis"
    spec = request_context(q, q)
    assert structured_scope_error(SQL_URUT_UANG, spec) is None
    assert structured_scope_error(SQL_URUT_JUMLAH, spec)


def test_ukuran_kata_benda_yang_bukan_kosakata_ukur_tetap_diperiksa():
    """'berdasarkan piutang' adalah ukuran uang, bukan sekadar kata benda asing."""
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import _user_asked_for_measure
    spec = request_context("tampilkan 5 pelanggan teratas berdasarkan piutang",
                           "tampilkan 5 pelanggan teratas berdasarkan piutang")
    assert _user_asked_for_measure(spec)


def test_ukuran_tidak_diperiksa_bila_sumber_nominal_tidak_diketahui():
    """Tanpa amount_source, menolak berarti mengulang bug lama: query benar ditolak."""
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import structured_scope_error
    q = "top 5 pelanggan berdasarkan nilai faktur servis"
    spec = request_context(q, q)
    for domain in (spec.get("domains") or {}).values():
        domain.pop("amount_source", None)
    assert structured_scope_error(SQL_URUT_JUMLAH, spec) is None


@pytest.mark.parametrize("question", [
    "tampilkan 5 work order servis terbaru",
    "5 pelanggan terbaru berdasarkan tanggal",
])
def test_urutan_tanggal_bukan_ukuran_bisnis(question):
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import _user_asked_for_measure
    spec = request_context(question, question)
    assert not _user_asked_for_measure(spec)


# --- Kontrak daftar N baris: LIMIT tanpa ORDER BY menampilkan baris sembarang ---

def test_daftar_tanpa_urutan_ditolak():
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import structured_scope_error
    q = "tampilkan 5 work order servis terbaru"
    spec = request_context(q, q)
    sql = "SELECT nomor FROM srvt_order LIMIT 5"
    assert structured_scope_error(sql, spec)


def test_daftar_dengan_urutan_diterima():
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import structured_scope_error
    q = "tampilkan 5 work order servis terbaru"
    spec = request_context(q, q)
    sql = "SELECT nomor FROM srvt_order ORDER BY tanggal DESC LIMIT 5"
    assert structured_scope_error(sql, spec) is None


def test_ranking_penjualan_tetap_diterima():
    """Peringkat memakai window function tanpa LIMIT luar: bukan daftar sembarang."""
    from app.services.vanna_context import request_context
    from app.services.result_shape_guard import structured_scope_error
    q = "top 5 pelanggan servis berdasarkan jumlah faktur"
    spec = request_context(q, q)
    sql = ("WITH r AS (SELECT c.nama,COUNT(*) AS n FROM srvt_faktur f "
           "JOIN crm_pelanggan c ON c.id=f.pelanggan_id GROUP BY c.nama) "
           "SELECT * FROM (SELECT nama,n,ROW_NUMBER() OVER(ORDER BY n DESC) AS rn FROM r) t WHERE rn<=5")
    assert structured_scope_error(sql, spec) is None


_TANYA_84 = "Bandingkan omzet penjualan unit Januari 2024 dengan Januari 2025"


def _union_84(l1, l2, alias="periode", tahun2="2025", atas2=None):
    atas2 = atas2 or f"{tahun2}-02-01"
    return (f"SELECT '{l1}' AS {alias}, COALESCE(SUM(hjakhir), 0) AS omzet FROM untt_penjualan "
            "WHERE batal = FALSE AND retur = FALSE AND tanggal >= DATE '2024-01-01' AND tanggal < DATE '2024-02-01' "
            f"UNION ALL SELECT '{l2}' AS {alias}, COALESCE(SUM(hjakhir), 0) AS omzet FROM untt_penjualan "
            f"WHERE batal = FALSE AND retur = FALSE AND tanggal >= DATE '{tahun2}-01-01' AND tanggal < DATE '{atas2}'")


@pytest.mark.parametrize("label", [("2024", "2025"), ("2024-01", "2025-01"), ("Januari 2024", "Januari 2025")])
def test_union_berlabel_periode_dengan_filter_per_cabang_memisahkan_tahun(label):
    # Eval #739/#740 kasus 84: bentuk ini ditolak gerbang intent walau tiap tahun terpisah.
    assert validate_requested_result_shape(_union_84(*label), _TANYA_84) is None


@pytest.mark.parametrize("sql", [
    _union_84("2024-01", "2025-01", tahun2="2024"),               # label 2025, data 2024
    _union_84("2025-01", "2024-01"),                               # label tertukar
    _union_84("Januari 2024", "Januari 2024"),                     # 2025 tidak berlabel
    _union_84("Januari 2024", "Januari 2025", atas2="2026-02-01"), # cabang 2025 melebar ke 2026
    _union_84("Total", "Januari 2025"),                            # cabang tanpa label tahun
    _union_84("Januari 2024 vs 2025", "Januari 2025"),             # label menyebut dua tahun
])
def test_union_berlabel_yang_tidak_cocok_dengan_filternya_tetap_ditolak(sql):
    assert validate_requested_result_shape(sql, _TANYA_84)


# Eval #763-768 kasus 75: "rata-rata harga jual per unit tahun 2025" ditolak karena
# "per unit tahun 2025" dibaca sebagai dimensi tahun, padahal jawabannya satu angka.
@pytest.mark.parametrize("pertanyaan,harapan", [
    ("Berapa rata-rata harga jual per unit tahun 2025?", []),
    ("Berapa rata-rata jasa dan parts per faktur servis tahun 2025?", []),
    ("berikan rincian penjualan per kuartal di tahun 2025", ["quarter"]),
    ("Berapa rata-rata omzet per bulan tahun 2025?", ["month"]),
    # Frasa yang diawali "tahun", rentang, dan beberapa tahun tetap dimensi tahun.
    ("Berapa omzet per tahun?", ["year"]),
    ("omzet per tahun 2019 sampai 2025", ["year"]),
    ("omzet per cabang dan tahun 2025", ["dealer", "year"]),
    ("Rata-rata nilai penjualan per transaksi, per model, masing-masing tahun 2024 dan 2025.",
     ["model", "year"]),
])
def test_tahun_bertanggal_setelah_penyebut_adalah_periode_bukan_dimensi(pertanyaan, harapan):
    assert requested_group_dimensions(pertanyaan) == harapan


def test_rata_rata_per_unit_satu_tahun_menerima_satu_angka():
    sql = ("SELECT SUM(hjakhir) / NULLIF(COUNT(nomor), 0) AS rata_rata FROM untt_penjualan "
           "WHERE batal = FALSE AND retur = FALSE "
           "AND tanggal >= DATE '2025-01-01' AND tanggal < DATE '2026-01-01'")
    assert validate_requested_result_shape(sql, "Berapa rata-rata harga jual per unit tahun 2025?") is None

