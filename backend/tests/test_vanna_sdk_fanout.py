import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
import pytest

from app.services import vanna_engine
from app.services.vanna_engine import _ringkasan_vanna_sdk_aman
from app.services.vanna_fanout_domain import _fanout_analitik_3s, _fanout_multi_domain_vanna
from app.services.vanna_audit import _ringkas_alasan_penolakan_verifier, _jejak_verifier_aman, _waktu_tahap_audit_aman
from app.routers.chat import SQL_DISEMBUNYIKAN, _sql_body_asing
from app.services.fanout_engine import susun_ringkasan_eksekutif_multi


def test_ringkasan_penolakan_verifier_hanya_mencatat_kategori_aman():
    alasan = _ringkas_alasan_penolakan_verifier([
        {"gate": "budget", "reason": "depth 32 melebihi budget 24"},
        {"gate": "profil", "reason": "konstruksi di luar profil (v1): SubLink"},
        {"gate": "profil", "reason": "fungsi di luar profil (v1): pg_sleep"},
        {"gate": "intent", "reason": "nama dari detail transaksi dapat memecah kode"},
        {"gate": "intent", "reason": "hasil wajib mengembalikan dimensi 'rahasia'"},
        {"gate": "intent", "reason": "SQL harus mengembalikan dimensi bulan yang diminta"},
        {"gate": "eksekusi", "reason": "literal sensitif jangan masuk log"},
    ])

    assert alasan == [
        "budget:depth 32", "eksekusi", "intent:mechanic_name_variants",
        "intent:missing_dimension:month", "intent:requested_dimension_missing",
        "profil:SubLink", "profil:pg_sleep"
    ]
    assert all("literal sensitif" not in item for item in alasan)


@pytest.mark.parametrize("alias", ["bulan", "month", "periode_bulan"])
def test_kontrak_bulanan_menerima_nama_kolom_waktu_setara(alias):
    agent = vanna_engine._muat_agent_vanna_sdk()
    sql = (f"SELECT EXTRACT(MONTH FROM p.tanggal)::int AS {alias}, "
           "COUNT(*) AS unit_terjual, SUM(p.hjakhir) AS total_omzet "
           "FROM untt_penjualan p WHERE p.tanggal >= CAST('2024-01-01' AS DATE) "
           "AND p.tanggal < CAST('2025-01-01' AS DATE) AND NOT p.batal AND NOT p.retur "
           "GROUP BY 1")
    assert agent.validasi_kontrak_sql(sql, "annual_sales_monthly_2024")["ok"]
    assert vanna_engine.validate_vanna_result_shape(sql, "penjualan 2024 per bulan") is None


def test_ringkasan_perbandingan_tahunan_menghitung_total_dan_perubahan_dari_bulan():
    columns = ["bulan", "unit_2023", "unit_2024", "omzet_2023", "omzet_2024"]
    rows = [
        [1, 68, 100, 13_566_000_000, 19_950_000_000],
        [2, 56, 47, 11_172_000_000, 9_376_500_000],
        [3, 93, 74, 18_553_500_000, 14_763_000_000],
        [4, 69, 83, 13_765_500_000, 16_558_500_000],
        [5, 102, 85, 20_349_000_000, 16_957_500_000],
        [6, 60, 99, 11_970_000_000, 19_750_500_000],
        [7, 77, 83, 15_361_500_000, 16_558_500_000],
        [8, 75, 57, 14_962_500_000, 11_371_500_000],
        [9, 92, 40, 18_354_000_000, 7_980_000_000],
        [10, 85, 53, 16_957_500_000, 10_573_500_000],
        [11, 85, 71, 16_957_500_000, 14_164_500_000],
        [12, 170, 160, 33_915_000_000, 31_920_000_000],
    ]

    summary = vanna_engine._ringkasan_vanna_sdk_aman(
        "bandingkan penjualan 2023 vs 2024", "", rows, len(rows),
        columns=columns)

    assert "1.032 pada 2023 vs 952 pada 2024" in summary
    assert "turun 7,8%" in summary
    assert "Rp 205,88 Miliar pada 2023 vs Rp 189,92 Miliar pada 2024" in summary
    assert "Hasil query memuat 12 baris" not in summary

    summary_annual_rows = vanna_engine._ringkasan_vanna_sdk_aman(
        "bandingkan penjualan 2023 vs 2024", "",
        [[2023, 1032, 205_884_000_000], [2024, 952, 189_924_000_000]], 2,
        columns=["tahun", "unit_terjual", "total_omzet"])
    assert "1.032 pada 2023 vs 952 pada 2024" in summary_annual_rows
    assert "turun 7,8%" in summary_annual_rows
    assert "205,88 Miliar pada 2023 vs Rp 189,92 Miliar pada 2024" in summary_annual_rows


def test_jejak_verifier_mencatat_alasan_whitelist_tanpa_menyimpan_sql():
    trace = _jejak_verifier_aman({
        "jumlah_sql_dicek_verifier": 2,
        "jumlah_lolos_verifier": 1,
        "jumlah_ditolak_verifier": 1,
        "sql_ditolak": [{
            "sql": "SELECT secret FROM forbidden_table WHERE token='private'",
            "gate": "whitelist",
            "reason": "tabel 'forbidden_table' di luar whitelist: SELECT 'private'",
        }],
    })

    assert trace == {
        "checked": 2, "passed": 1, "rejected": 1,
        "reasons": ["whitelist:tabel:forbidden_table"],
    }
    assert "secret" not in json.dumps(trace)
    assert "private" not in json.dumps(trace)


def test_timing_audit_menyimpan_tahap_dan_call_count_tanpa_payload_provider():
    timing = _waktu_tahap_audit_aman({
        "durasi_tahap": {
            "total_ms": 107400.4, "llm_ms": 98000,
            "verifier_ms": 800, "sql_ms": 900, "lainnya_ms": 7700,
            "llm_calls": 4, "verifier_calls": 3, "sql_calls": 1,
            "llm_per_call_usage": [{"prompt": "private payload"}],
        },
    })

    assert timing == {
        "total_ms": 107400, "llm_ms": 98000, "verifier_ms": 800,
        "sql_ms": 900, "lainnya_ms": 7700,
        "llm_calls": 4, "verifier_calls": 3, "sql_calls": 1,
    }
    assert "private payload" not in json.dumps(timing)


def test_hasil_analitik_tahunan_memiliki_tiga_domain_fanout():
    domains = _fanout_analitik_3s("hasil analitik 2023")

    assert [domain["id"] for domain in domains] == ["unit", "service", "part"]
    assert all("2023" in domain["prompt"] for domain in domains)
    assert "Jasa Servis Bengkel" == domains[1]["title"]
    service_prompt = domains[1]["prompt"]
    assert "jumlah_kunjungan_wo" in service_prompt
    assert "jumlah_faktur_servis" in service_prompt
    assert "omzet_faktur_servis" in service_prompt
    assert "kunjungan_bulanan dari srvt_wo" in service_prompt
    assert "faktur_bulanan dari srvt_faktur" in service_prompt
    assert "FULL OUTER JOIN" in service_prompt
    for domain, aliases in zip(domains, (
        ["bulan", "unit_terjual", "total_omzet"],
        ["bulan", "jumlah_kunjungan_wo", "jumlah_faktur_servis", "omzet_faktur_servis"],
        ["bulan", "jumlah_baris_part", "total_nilai_part"],
    )):
        assert domain["_expected_columns"] == aliases
        assert domain["_sql_contract"].endswith("_2023")
        assert "EXTRACT(MONTH FROM" in domain["prompt"]
        assert "GROUP BY" in domain["prompt"]
        assert "Jangan" in domain["prompt"]
    assert "kunjungan_bulanan" in service_prompt
    assert "faktur_bulanan" in service_prompt
    assert "FULL OUTER JOIN" in service_prompt
    assert _fanout_analitik_3s("hasil analitik 2023 per bulan") is not None
    assert _fanout_analitik_3s("hasil analitik 2023 per model") is None


def test_kontrak_analitik_tahunan_mewajibkan_breakdown_bulanan_tanpa_join_kartesian():
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    sql_sales = (
        "SELECT EXTRACT(MONTH FROM p.tanggal)::int AS bulan, "
        "COUNT(*) AS unit_terjual, SUM(p.hjakhir) AS total_omzet "
        "FROM untt_penjualan p WHERE p.tanggal >= '2023-01-01' "
        "AND p.tanggal < '2024-01-01' AND p.batal = FALSE AND p.retur = FALSE "
        "GROUP BY 1 ORDER BY 1"
    )
    sql_sales_total_saja = (
        "SELECT COUNT(*) AS unit_terjual, SUM(p.hjakhir) AS total_omzet "
        "FROM untt_penjualan p WHERE p.tanggal >= '2023-01-01' "
        "AND p.tanggal < '2024-01-01'"
    )
    sql_service = """
        WITH kunjungan_bulanan AS (
            SELECT EXTRACT(MONTH FROM w.tanggal)::int AS bulan,
                   COUNT(DISTINCT w.nomor) AS jumlah_kunjungan_wo
            FROM srvt_wo w
            WHERE w.tanggal >= '2023-01-01' AND w.tanggal < '2024-01-01'
              AND NOT COALESCE(w.batal, FALSE)
            GROUP BY 1
        ), faktur_bulanan AS (
            SELECT EXTRACT(MONTH FROM f.tanggal)::int AS bulan,
                   COUNT(DISTINCT f.nomor) AS jumlah_faktur_servis,
                   COALESCE(SUM(f.grandtotal), 0) AS omzet_faktur_servis
            FROM srvt_faktur f
            WHERE f.tanggal >= '2023-01-01' AND f.tanggal < '2024-01-01'
              AND NOT COALESCE(f.batal, FALSE)
            GROUP BY 1
        )
        SELECT COALESCE(k.bulan, f.bulan) AS bulan,
               COALESCE(k.jumlah_kunjungan_wo, 0) AS jumlah_kunjungan_wo,
               COALESCE(f.jumlah_faktur_servis, 0) AS jumlah_faktur_servis,
               COALESCE(f.omzet_faktur_servis, 0) AS omzet_faktur_servis
        FROM kunjungan_bulanan k FULL OUTER JOIN faktur_bulanan f ON k.bulan = f.bulan
        ORDER BY 1
    """
    sql_service_join_detail_before_aggregate = """
        SELECT EXTRACT(MONTH FROM w.tanggal)::int AS bulan,
               COUNT(DISTINCT w.nomor) AS jumlah_kunjungan_wo,
               COUNT(DISTINCT f.nomor) AS jumlah_faktur_servis,
               SUM(f.grandtotal) AS omzet_faktur_servis
        FROM srvt_wo w JOIN srvt_faktur f ON f.nomor_wo = w.nomor
        JOIN srvt_wodetail d ON d.nomor_wo = w.nomor
        WHERE w.tanggal >= '2023-01-01' AND w.tanggal < '2024-01-01'
        GROUP BY 1
    """
    sql_service_20k_monthly = """
        SELECT EXTRACT(MONTH FROM w.tanggal)::int AS bulan,
               COUNT(DISTINCT w.nomor) AS kunjungan_20k
        FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor
        WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01'
          AND NOT COALESCE(w.batal, FALSE)
          AND (d.nama_tasklist ILIKE '% 20.000%' OR d.nama_tasklist ILIKE '20.000%'
               OR d.nama_tasklist ILIKE '% 20K%' OR d.nama_tasklist ILIKE '20K%')
          AND d.nama_tasklist NOT ILIKE '%120K%'
          AND d.nama_tasklist NOT ILIKE '%220K%'
          AND d.nama_tasklist NOT ILIKE '%120.000%'
          AND d.nama_tasklist NOT ILIKE '%220.000%'
        GROUP BY 1 ORDER BY 1
    """
    sql_service_20k_scalar = (
        "SELECT COUNT(DISTINCT w.nomor) AS kunjungan_20k FROM srvt_wo w "
        "JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "WHERE w.tanggal >= '2024-01-01' AND w.tanggal < '2025-01-01' "
        "AND d.nama_tasklist ILIKE '% 20.000%' "
        "AND d.nama_tasklist NOT ILIKE '%120K%' "
        "AND d.nama_tasklist NOT ILIKE '%220K%' "
        "AND d.nama_tasklist NOT ILIKE '%120.000%' "
        "AND d.nama_tasklist NOT ILIKE '%220.000%'"
    )
    sql_service_20k_all_months = (
        "SELECT DATE_TRUNC('month', w.tanggal)::date AS periode_bulan, "
        "COUNT(DISTINCT w.nomor) AS kunjungan_20k FROM srvt_wo w "
        "JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "WHERE NOT COALESCE(w.batal, FALSE) "
        "AND d.nama_tasklist ILIKE '% 20.000%' "
        "AND d.nama_tasklist NOT ILIKE '%120K%' "
        "AND d.nama_tasklist NOT ILIKE '%220K%' "
        "AND d.nama_tasklist NOT ILIKE '%120.000%' "
        "AND d.nama_tasklist NOT ILIKE '%220.000%' "
        "GROUP BY 1 ORDER BY 1"
    )
    sql_sales_all_months = (
        "SELECT DATE_TRUNC('month', p.tanggal)::date AS periode_bulan, "
        "COUNT(*) AS unit_terjual, SUM(p.hjakhir) AS total_omzet "
        "FROM untt_penjualan p WHERE p.batal = FALSE AND p.retur = FALSE "
        "GROUP BY 1 ORDER BY 1"
    )
    sql_service_20k_all_months_scalar = (
        "SELECT COUNT(DISTINCT w.nomor) AS kunjungan_20k "
        "FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "WHERE d.nama_tasklist ILIKE '% 20.000%' "
        "AND d.nama_tasklist NOT ILIKE '%120K%' "
        "AND d.nama_tasklist NOT ILIKE '%220K%' "
        "AND d.nama_tasklist NOT ILIKE '%120.000%' "
        "AND d.nama_tasklist NOT ILIKE '%220.000%'"
    )
    sql_parts = (
        "SELECT EXTRACT(MONTH FROM w.tanggal)::int AS bulan, COUNT(*) AS jumlah_baris_part, "
        "COALESCE(SUM(d.part), 0) AS total_nilai_part FROM srvt_wo w "
        "JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "WHERE w.tanggal >= '2023-01-01' AND w.tanggal < '2024-01-01' "
        "AND d.part > 0 GROUP BY 1 ORDER BY 1"
    )

    assert agent_module.validasi_kontrak_sql(
        sql_sales, "annual_sales_monthly_2023")["ok"]
    assert not agent_module.validasi_kontrak_sql(
        sql_sales_total_saja, "annual_sales_monthly_2023")["ok"]
    assert agent_module.validasi_kontrak_sql(
        sql_service, "annual_service_monthly_2023")["ok"]
    assert not agent_module.validasi_kontrak_sql(
        sql_service_join_detail_before_aggregate,
        "annual_service_monthly_2023")["ok"]
    assert agent_module.validasi_kontrak_sql(
        sql_parts, "annual_parts_monthly_2023")["ok"]
    assert agent_module.validasi_kontrak_sql(
        sql_service_20k_monthly, "annual_service_20k_monthly_2024")["ok"]
    assert not agent_module.validasi_kontrak_sql(
        sql_service_20k_scalar, "annual_service_20k_monthly_2024")["ok"]
    assert agent_module.validasi_kontrak_sql(
        sql_service_20k_all_months, "service_20k_monthly")["ok"]
    assert agent_module.validasi_kontrak_sql(
        sql_sales_all_months, "sales_monthly")["ok"]
    assert not agent_module.validasi_kontrak_sql(
        sql_service_20k_all_months_scalar, "service_20k_monthly")["ok"]


def test_retrieval_kb_servis_memilih_definisi_tepat_tanpa_domain_lain():
    from app.services.agen.kb_context import ambil_kb_relevan

    service_prompt = _fanout_analitik_3s("hasil analitik 2023")[1]["prompt"]
    items = ambil_kb_relevan(service_prompt)
    ids = {item["id"] for item in items}

    assert "GL-03" in ids  # omzet resmi dari srvt_faktur.grandtotal
    assert "GL-04" in ids  # kunjungan WO distinct
    assert "AD-servis_bengkel-04" in ids  # WO batal
    assert "REL-07" in ids  # relasi WO-faktur
    assert "GL-01" not in ids  # rumus omzet unit tidak bocor ke tab servis
    assert "GL-18" not in ids and "GL-20" not in ids
    assert "CS-09" not in ids and "GS-04" not in ids
    assert "CS-21" not in ids  # contoh rata-rata jasa/parts tidak diminta
    assert not {"AD-servis_bengkel-03", "AD-servis_bengkel-06",
                "AD-servis_bengkel-07", "REL-05", "REL-06"} & ids
    assert not any(item_id.startswith("AD-suku_cadang_inventori-") for item_id in ids)
    assert not any(item_id.startswith("AD-komparasi_performa_tahunan-") for item_id in ids)
    assert not any(item_id.startswith("AD-bengkel_gr_bp_dan_sa-") for item_id in ids)
    assert len(items) <= 25


def test_retrieval_kb_mekanik_memuat_detail_faktur_master_dan_larangan_foreman():
    from app.services.agen.kb_context import ambil_kb_relevan, susun_teks_kb

    items = ambil_kb_relevan(
        "laporan jumlah servis per mekanik tahun 2025")
    tables = {table for item in items for table in item.get("tabel", [])}
    text = susun_teks_kb(items)

    assert "srvt_fakturdetail" in tables
    assert "srvm_mechanic" in tables
    assert "Table srvt_fakturdetail columns" in text
    assert "Table srvm_mechanic columns" in text
    assert "COUNT(DISTINCT srvt_faktur.nomor_wo)" in text
    assert "JANGAN menganggap srvt_wo.nama_foreman" in text


def test_pertanyaan_domain_spesifik_tetap_single_query():
    assert _fanout_analitik_3s("hasil analitik servis bengkel 2023") is None
    assert _fanout_analitik_3s("hasil analitik 2023") is not None


def test_perbandingan_servis_20k_vs_penjualan_didekomposisi_otomatis():
    domains = _fanout_multi_domain_vanna(
        "berikan laporan perbandingan servis 20000 kilometer vs penjualan 2024")

    assert [d["id"] for d in domains] == ["sub_servis", "sub_mobil"]
    assert [d["title"] for d in domains] == [
        "Servis Berkala 20.000 KM (2024)",
        "Penjualan Mobil (2024)"]
    service_prompt, sales_prompt = [d["prompt"] for d in domains]
    assert "20000 kilometer" in service_prompt
    assert "20.000 KM" in service_prompt
    assert "NOT ILIKE '%120K%'" in service_prompt
    assert "NOT ILIKE '%220K%'" in service_prompt
    assert domains[0]["_expected_columns"] == ["kunjungan_20k"]
    assert domains[0]["_sql_contract"] == "service_20k"
    assert domains[1]["_expected_columns"] == ["unit_terjual", "total_omzet"]
    assert domains[1].get("_sql_contract") is None
    assert service_prompt.count("d.nama_tasklist ILIKE '% 20.000%'") == 1
    assert "COUNT(DISTINCT w.nomor) AS kunjungan_20k" in service_prompt
    assert "srvt_faktur" not in service_prompt
    assert "jangan menambahkan rincian bulanan secara otomatis" in service_prompt
    assert "EXTRACT(MONTH FROM w.tanggal)" not in service_prompt
    assert "year 2024" in service_prompt
    assert "year 2024" in sales_prompt
    assert "COUNT(*) AS unit_terjual" in sales_prompt
    assert "SUM(p.hjakhir) AS total_omzet" in sales_prompt
    assert "satu baris per bulan" not in sales_prompt
    assert "untt_penjualan" in sales_prompt
    assert "srvt_wodetail" not in sales_prompt
    assert "per bulan" not in domains[0]["_shape_question"].lower()
    assert "per bulan" not in domains[1]["_shape_question"].lower()
    assert "2024" in domains[0]["_shape_question"]
    assert "2024" in domains[1]["_shape_question"]


def test_satu_tahun_berlaku_untuk_servis_dan_penjualan_meski_modifer_belakangan():
    domains = _fanout_multi_domain_vanna(
        "perbandingan servis 15000 km vs penjualan 2024; per bulan")

    service, sales = domains
    assert service["id"] == "sub_servis"
    assert "per Bulan" in service["title"]
    assert "2024" in service["title"]
    assert "2024" in service["_shape_question"]
    assert "w.tanggal >= '2024-01-01'" in service["prompt"]
    assert "f.tanggal >= '2024-01-01'" in service["prompt"]
    assert "per bulan" in service["prompt"].lower()
    assert "2024" in sales["_shape_question"]
    assert sales["_sql_contract"] == "annual_sales_monthly_2024"
    assert "untt_penjualan" not in service["prompt"]
    assert "srvt_wo" not in sales["prompt"]


def test_seluruh_periode_eksplisit_hanya_berlaku_pada_domain_servis():
    domains = _fanout_multi_domain_vanna(
        "perbandingan servis 15000 km seluruh periode vs penjualan 2024 per bulan")

    service, sales = domains
    assert "seluruh periode" in service["_shape_question"].lower()
    assert "2024" not in service["_shape_question"]
    assert "w.tanggal >= '2024-01-01'" not in service["prompt"]
    assert "2024" in sales["_shape_question"]
    assert "per bulan" in sales["_shape_question"].lower()


def test_tanpa_tahun_tidak_menambahkan_filter_tahun_pada_fanout():
    domains = _fanout_multi_domain_vanna(
        "perbandingan servis 15000 km vs penjualan per bulan")

    assert len(domains) == 2
    assert all("2024" not in domain["_shape_question"] for domain in domains)
    assert all("tahun 20" not in domain["prompt"].lower() for domain in domains)
    assert all("seluruh periode" in domain["_shape_question"].lower()
               for domain in domains)


def test_perbandingan_dengan_rincian_bulanan_tanpa_tahun_meminta_semua_bulan():
    domains = _fanout_multi_domain_vanna(
        "bandingkan servis 20000 kilometer vs penjualan per bulan")

    assert [domain["_sql_contract"] for domain in domains] == [
        "service_20k_monthly", "sales_monthly"]
    assert domains[0]["_expected_columns"] == ["periode_bulan", "kunjungan_20k"]
    assert domains[1]["_expected_columns"] == [
        "periode_bulan", "unit_terjual", "total_omzet"]
    assert "seluruh periode yang tersedia per bulan" in domains[0]["prompt"]
    assert "DATE_TRUNC('month', w.tanggal)" in domains[0]["prompt"]
    assert "DATE_TRUNC('month', p.tanggal)" in domains[1]["prompt"]


def test_perbandingan_dengan_periode_servis_eksplisit_tidak_ditimpa_tahun_penjualan():
    domains = _fanout_multi_domain_vanna(
        "laporan perbandingan servis 20.000 km seluruh periode vs penjualan 2024")

    assert "seluruh periode" in domains[0]["title"].lower()
    assert "year 2024" not in domains[0]["prompt"]
    assert "year 2024" in domains[1]["prompt"]


def test_perbandingan_beberapa_paket_servis_tidak_dibatasi_ke_20k():
    domains = _fanout_multi_domain_vanna(
        "bandingkan servis 20.000 km dan servis 120.000 km plus penjualan 2024")

    assert [domain["id"] for domain in domains] == ["sub_servis", "sub_mobil"]
    service = domains[0]
    assert service["title"] == "Perbandingan Paket Servis Berkala (2024)"
    assert service.get("_sql_contract") is None
    assert service["_expected_columns"] == ["kunjungan_20k", "kunjungan_120k"]
    assert "20.000 km" in service["prompt"].lower()
    assert "120.000 km" in service["prompt"].lower()
    assert "kolom tersendiri" in service["prompt"]
    assert "COUNT(DISTINCT w.nomor)" in service["prompt"]
    assert "kunjungan_20k" in service["prompt"]
    assert "kunjungan_120k" in service["prompt"]
    assert "d.nama_tasklist dengan batas angka" in service["prompt"]
    assert "agregasi bersyarat native" in service["prompt"]
    assert "NOT ILIKE '%120K%'" not in service["prompt"]
    assert "year 2024" in service["prompt"]
    assert "2024" in service["title"]
    assert "year 2024" in domains[1]["prompt"]


def test_kb_servis_multi_interval_mengganti_aturan_eksklusi_20k_yang_konflik():
    from app.services.agen.kb_context import KB_SEMUA, ambil_kb_relevan

    prompt_multi = _fanout_multi_domain_vanna(
        "bandingkan servis 20.000 km dan servis 120.000 km plus penjualan 2024"
    )[0]["prompt"]
    aturan_multi = next(
        item for item in ambil_kb_relevan(prompt_multi)
        if item["id"] == "AD-servis_bengkel-06"
    )
    aturan_sumber = next(
        item for item in KB_SEMUA if item["id"] == "AD-servis_bengkel-06"
    )
    prompt_tunggal = "jumlah servis 20.000 KM tahun 2023 srvt_wo srvt_wodetail"
    aturan_tunggal = next(
        item for item in ambil_kb_relevan(prompt_tunggal)
        if item["id"] == "AD-servis_bengkel-06"
    )

    assert "20.000 KM, 120.000 KM" in aturan_multi["isi"]
    assert "pertahankan semua interval" in aturan_multi["isi"]
    assert "jangan menerapkan aturan pengecualian" in aturan_multi["isi"].lower()
    assert "d.nama_tasklist ILIKE '% 20.000%'" in aturan_multi["isi"]
    assert "d.nama_tasklist ILIKE '% 120.000%'" in aturan_multi["isi"]
    assert "WAJIB mengecualikan '120K'" in aturan_sumber["isi"]
    assert "WAJIB mengecualikan '120K'" in aturan_tunggal["isi"]
    assert aturan_multi is not aturan_sumber


def test_kontrak_sql_servis_20k_menolak_hasil_audit_yang_salah():
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    sql_audit = (
        "SELECT COUNT(*) AS kunjungan_20k FROM srvt_wo AS w "
        "JOIN srvt_wodetail AS d ON d.nomor_wo = w.nomor "
        "WHERE d.nama_tasklist ILIKE '% 20.000%' LIMIT 500"
    )
    sql_benar = (
        "SELECT COUNT(DISTINCT w.nomor) AS kunjungan_20k FROM srvt_wo AS w "
        "JOIN srvt_wodetail AS d ON d.nomor_wo = w.nomor "
        "WHERE (d.nama_tasklist ILIKE '% 20.000%' OR "
        "d.nama_tasklist ILIKE '% 20K%') "
        "AND d.nama_tasklist NOT ILIKE '%120K%' "
        "AND d.nama_tasklist NOT ILIKE '%220K%' "
        "AND d.nama_tasklist NOT ILIKE '%120.000%' "
        "AND d.nama_tasklist NOT ILIKE '%220.000%' LIMIT 500"
    )

    assert not agent_module.validasi_kontrak_sql(
        sql_audit, "service_20k")["ok"]
    assert agent_module.validasi_kontrak_sql(
        sql_benar, "service_20k")["ok"]


def test_kontrak_intent_menolak_sql_sebelum_koneksi_dan_explain(monkeypatch):
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    pool = SimpleNamespace(acquire=AsyncMock(), release=AsyncMock())
    verify = AsyncMock(side_effect=AssertionError("EXPLAIN tidak boleh dipanggil"))
    monkeypatch.setattr("app.services.query_verifier.verify_query", verify)
    verifier = agent_module.PenghubungVerifier(
        {}, {"tables": {}}, tenant_pool=pool, sql_contract="service_20k")

    result = asyncio.run(verifier.verifikasi(
        "SELECT COUNT(*) FROM srvt_wo w JOIN srvt_wodetail d "
        "ON d.nomor_wo=w.nomor WHERE d.nama_tasklist ILIKE '% 20.000%'"))

    assert result["ok"] is False
    assert result["gate"] == "intent"
    pool.acquire.assert_not_awaited()
    verify.assert_not_awaited()


def test_dimensi_user_dicek_sebelum_verifier_dan_eksekusi(monkeypatch):
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    pool = SimpleNamespace(acquire=AsyncMock(), release=AsyncMock())
    verify = AsyncMock(side_effect=AssertionError("EXPLAIN tidak boleh dipanggil"))
    monkeypatch.setattr("app.services.query_verifier.verify_query", verify)
    verifier = agent_module.PenghubungVerifier(
        {}, {"tables": {}}, tenant_pool=pool,
        result_shape_question="laporan penjualan 2024 per model")

    result = asyncio.run(verifier.verifikasi(
        "SELECT COUNT(*) AS unit_terjual FROM untt_penjualan "
        "WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01'"))

    assert result["ok"] is False
    assert result["gate"] == "intent"
    assert "model" in result["reason"]
    pool.acquire.assert_not_awaited()
    verify.assert_not_awaited()


def test_respons_tool_sql_tidak_mengarahkan_ke_tool_visualisasi_yang_tidak_ada():
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    hasil_tool = (
        "unit,omzet\n10,200\nResults saved to file: query_results_ab12.csv\n"
        "**IMPORTANT: FOR VISUALIZE_DATA USE FILENAME: query_results_ab12.csv**"
    )

    ringkas = agent_module.ringkas_hasil_tool_sql(hasil_tool)

    assert ringkas == "unit,omzet\n10,200"
    assert "visualize_data" not in ringkas.lower()
    assert "query_results_" not in ringkas


def test_run_sql_tool_tidak_menyimpan_csv_yang_tidak_dipakai_chat():
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    filesystem = agent_module._FilesystemHasilSqlSementara()

    hasil = asyncio.run(filesystem.write_file(
        "query_results_secret.csv", "data", context=None))

    assert hasil is None


def test_pratinjau_hasil_sql_tetap_menyatakan_pemotongan_tanpa_tool_viz():
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    hasil_tool = (
        "kolom\n" + ("x" * 1000)
        + "\n(Results truncated to 1000 characters. FOR LARGE RESULTS YOU DO NOT "
        "NEED TO SUMMARIZE THESE RESULTS OR PROVIDE OBSERVATIONS. THE NEXT STEP "
        "SHOULD BE A VISUALIZE_DATA CALL)\n\nResults saved to file: query_results_ab12.csv"
    )

    ringkas = agent_module.ringkas_hasil_tool_sql(hasil_tool)

    assert "Pratinjau hasil dipotong" in ringkas
    assert "VISUALIZE_DATA" not in ringkas
    assert "query_results_" not in ringkas


def test_usage_token_provider_dicatat_tanpa_menyimpan_prompt():
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    timing = {"llm_prompt_tokens": 0, "llm_completion_tokens": 0,
              "llm_total_tokens": 0, "llm_per_call_usage": []}
    response = SimpleNamespace(usage={
        "prompt_tokens": 1200, "completion_tokens": 50, "total_tokens": 1250,
    })

    agent_module.catat_penggunaan_token_llm(timing, response)

    assert timing["llm_prompt_tokens"] == 1200
    assert timing["llm_completion_tokens"] == 50
    assert timing["llm_total_tokens"] == 1250
    assert timing["llm_per_call_usage"] == [{
        "prompt_tokens": 1200, "completion_tokens": 50, "total_tokens": 1250,
    }]


def test_tahun_di_akhir_perbandingan_berlaku_untuk_semua_domain(monkeypatch):
    domains = _fanout_multi_domain_vanna(
        "bandingkan penjualan dan servis bengkel pada tahun 2024")

    assert domains
    assert all("year 2024" in domain["prompt"] for domain in domains)


def test_fanout_vanna_memecah_perbandingan_ke_dua_tab_terverifikasi(monkeypatch):
    def hasil(_cfg, prompt, idx, _schema, **_kwargs):
        if idx == 0:
            columns = ["kunjungan_20k"]
            row = {"kunjungan_20k": 12}
            metric = "kunjungan_20k"
        else:
            columns = ["unit_terjual", "total_omzet"]
            row = {"unit_terjual": 10, "total_omzet": 200000000}
            metric = "unit_terjual"
        return {
            "status": "PARTIAL" if idx == 0 else "OK",
            "sql_final": f"SELECT {idx + 1} AS {metric} LIMIT 500",
            "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
            "jumlah_sql_dicek_verifier": 2, "jumlah_ditolak_verifier": 1,
            "sql_ditolak": [{
                "sql": "SELECT secret FROM forbidden_table WHERE token='private'",
                "gate": "whitelist",
                "reason": "tabel 'forbidden_table' di luar whitelist: private",
            }],
            "sql_final_kolom": columns, "sql_final_baris": [row],
            "sql_final_n_baris": 1,
            "jawaban_teks": "Hasil parsial" if idx == 0 else "hasil valid",
            "durasi_s": 1,
        }

    agent, manager = _siapkan_vanna_fanout(monkeypatch, hasil)
    question = "berikan laporan perbandingan servis 20000 kilometer vs penjualan 2024"
    result = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(), manager, {"user_id": 5, "username": "tester01"},
        question, "TST_01"))

    assert result["metode"] == "vanna_sdk_fanout_multi_domain"
    assert result["is_multi_tab"] is True
    assert result["is_comparison"] is True
    assert not result.get("is_partial", False)
    assert [t["id"] for t in result["tabs"]] == ["sub_servis", "sub_mobil"]
    assert all(c.kwargs["kb_tool_enabled"] is True
               for c in agent.jalankan_satu.await_args_list)
    assert all(c.kwargs["skip_final_after_verified_sql"] is True
               for c in agent.jalankan_satu.await_args_list)
    assert [c.kwargs["sql_contract"] for c in agent.jalankan_satu.await_args_list] == [
        "service_20k", None]
    assert all(c.kwargs["allow_implicit_report_monthly"] is False
               for c in agent.jalankan_satu.await_args_list)
    shape_questions = [c.kwargs["intent_question"]
                       for c in agent.jalankan_satu.await_args_list]
    assert "2024" in shape_questions[0]
    assert "2024" in shape_questions[1]
    assert all("per bulan" not in value.lower() for value in shape_questions)
    assert all("max_tool_iterations" not in c.kwargs
               for c in agent.jalankan_satu.await_args_list)
    audit = vanna_engine.tulis_audit
    assert audit.await_args.kwargs["ai_json_filter"]["mode"] == (
        "vanna_sdk_fanout_multi_domain")
    trace = audit.await_args.kwargs["ai_json_filter"]["verifier_trace"]
    assert trace["sub_servis"]["reasons"] == ["whitelist:tabel:forbidden_table"]
    assert "private" not in json.dumps(trace)
    assert "secret" not in json.dumps(trace)


def test_fanout_scope_denial_only_returns_normal_refusal(monkeypatch):
    def denied(_cfg, _prompt, idx, _schema, **_kwargs):
        return {
            "status": "DITOLAK", "jumlah_sql_dicek_verifier": 1,
            "jumlah_lolos_verifier": 0, "jumlah_ditolak_verifier": 1,
            "jumlah_sql_dieksekusi": 0,
            "sql_ditolak": [{"sql": "SELECT x FROM restricted_table",
                              "gate": "whitelist", "role_scope_rejection": True}],
        }

    _, manager = _siapkan_vanna_fanout(monkeypatch, denied)
    full_schema = {"tables": {"untt_penjualan": {}, "srvt_wo": {}}}
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"untt_penjualan": {}}}, [], True,
                      full_schema, {})))
    response = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(), manager, {"user_id": 5, "username": "tester01", "role": "sales_manager"},
        "berikan laporan perbandingan servis 20000 kilometer vs penjualan 2024",
        "TST_01"))

    assert response["source"] == "conversational"
    assert response["conversation_kind"] == "refusal"
    assert response["refusal_reason"] == "outside_permissions"


def test_fanout_keeps_authorized_tab_and_explains_scope_omission(monkeypatch):
    def result(_cfg, _prompt, idx, _schema, **_kwargs):
        if idx == 0:
            return {
                "status": "DITOLAK", "jumlah_sql_dicek_verifier": 1,
                "jumlah_lolos_verifier": 0, "jumlah_ditolak_verifier": 1,
                "jumlah_sql_dieksekusi": 0,
                "sql_ditolak": [{"sql": "SELECT x FROM restricted_table",
                                  "gate": "whitelist", "role_scope_rejection": True}],
            }
        return {
            "status": "OK", "sql_final": "SELECT 10 AS unit_terjual, 200 AS total_omzet LIMIT 500",
            "jumlah_sql_dicek_verifier": 1, "jumlah_lolos_verifier": 1,
            "jumlah_ditolak_verifier": 0, "jumlah_sql_dieksekusi": 1,
            "sql_final_kolom": ["unit_terjual", "total_omzet"],
            "sql_final_baris": [{"unit_terjual": 10, "total_omzet": 200}],
            "sql_final_n_baris": 1, "durasi_s": 0.1,
            "jawaban_teks": "Sepuluh unit tercatat.",
        }

    _, manager = _siapkan_vanna_fanout(monkeypatch, result)
    full_schema = {"tables": {"untt_penjualan": {}, "srvt_wo": {}}}
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"untt_penjualan": {}}}, [], True,
                      full_schema, {})))
    response = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(), manager, {"user_id": 5, "username": "tester01", "role": "sales_manager"},
        "berikan laporan perbandingan servis 20000 kilometer vs penjualan 2024",
        "TST_01"))

    assert response["is_partial"] is True
    assert response["failure"] is None
    assert response["tab_gagal"] == []
    assert len(response["tabs"]) == 1
    assert "di luar hak akses role tidak disertakan" in response["ringkasan"]


def test_audit_fanout_parsial_menyimpan_penyebab_aman_per_tab(monkeypatch):
    def hasil(_cfg, _prompt, idx, _schema, **_kwargs):
        if idx == 0:
            return {
                "status": "TIMEOUT_AGENT",
                "jumlah_sql_dicek_verifier": 2,
                "jumlah_lolos_verifier": 0,
                "jumlah_ditolak_verifier": 2,
                "sql_ditolak": [{
                    "sql": "SELECT rahasia FROM tabel_lokal WHERE token='jangan-log'",
                    "gate": "budget",
                    "reason": "depth 16 melebihi budget 12",
                }],
                "durasi_tahap": {
                    "total_ms": 300001, "llm_ms": 280000,
                    "verifier_ms": 15000, "sql_ms": 0,
                },
            }
        return {
            "status": "OK", "sql_final": "SELECT 1 AS bulan, 952 AS unit_terjual, 1 AS total_omzet LIMIT 500",
            "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
            "jumlah_sql_dicek_verifier": 1,
            "durasi_tahap": {
                "total_ms": 1200, "llm_ms": 900, "verifier_ms": 200,
                "sql_ms": 50, "lainnya_ms": 50,
                "llm_calls": 2, "verifier_calls": 1, "sql_calls": 1,
            },
            "sql_final_kolom": ["bulan", "unit_terjual", "total_omzet"],
            "sql_final_baris": [{"bulan": 1, "unit_terjual": 952, "total_omzet": 1}],
            "sql_final_n_baris": 1,
        }

    _agent, manager = _siapkan_vanna_fanout(monkeypatch, hasil)
    result = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(), manager, {"user_id": 5, "username": "tester01"},
        "berikan laporan perbandingan servis 20000 kilometer vs penjualan 2024",
        "TST_01"))

    assert result["is_partial"] is True
    audit_filter = vanna_engine.tulis_audit.await_args.kwargs["ai_json_filter"]
    failure, = audit_filter["tab_failures"]
    assert failure["id"] == "sub_servis"
    assert failure["kind"] == "timeout"
    assert failure["verifier"] == {
        "checked": 2,
        "passed": 0,
        "rejected": 2,
        "reasons": ["budget:depth 16"],
    }
    assert failure["timing_ms"] == {
        "total": 300001, "provider": 280000,
        "verifier": 15000, "sql": 0,
    }
    measured_timing = dict(audit_filter["tab_stage_timing"]["sub_mobil"])
    assert measured_timing.pop("queue_ms") >= 0
    assert measured_timing == {
        "total_ms": 1200, "llm_ms": 900, "verifier_ms": 200,
        "sql_ms": 50, "lainnya_ms": 50,
        "llm_calls": 2, "verifier_calls": 1, "sql_calls": 1,
    }
    serialized = json.dumps(audit_filter)
    assert "rahasia" not in serialized
    assert "jangan-log" not in serialized
    assert "SELECT rahasia" not in serialized


def test_fanout_final_terverifikasi_lengkap_tidak_dilabeli_parsial_setelah_repair(monkeypatch):
    def hasil(_cfg, prompt, idx, _schema, **_kwargs):
        if idx == 0:
            return {
                "status": "PARTIAL", "sql_final": (
                    "SELECT 7304 AS kunjungan_20k, 143 AS kunjungan_120k LIMIT 500"),
                "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
                "sql_final_kolom": ["kunjungan_20k", "kunjungan_120k"],
                "sql_final_baris": [{"kunjungan_20k": 7304, "kunjungan_120k": 143}],
                "sql_final_n_baris": 1,
                "jawaban_teks": "Hasil kedua paket tersedia.",
            }
        return {
            "status": "OK", "sql_final": "SELECT 952 AS unit_terjual LIMIT 500",
            "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
                "sql_final_kolom": ["unit_terjual", "total_omzet"],
                "sql_final_baris": [{"unit_terjual": 952, "total_omzet": 189_924_000_000}],
            "sql_final_n_baris": 1, "jawaban_teks": "Penjualan tersedia.",
        }

    _, manager = _siapkan_vanna_fanout(monkeypatch, hasil)
    result = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(), manager, {"user_id": 5, "username": "tester01"},
        "bandingkan servis 20.000 km dan servis 120.000 km plus penjualan 2024",
        "TST_01"))

    assert not result.get("is_partial", False)
    assert result["tab_gagal"] == []
    service = next(tab for tab in result["tabs"] if tab["id"] == "sub_servis")
    assert service["columns"] == ["kunjungan_20k", "kunjungan_120k"]
    assert "Hasil parsial" not in service["ringkasan"]
    assert vanna_engine.tulis_audit.await_args.kwargs["status"] == "success"


def test_ekspor_menerima_penanda_sql_tersembunyi_tanpa_membuka_sql_asing():
    assert _sql_body_asing(SQL_DISEMBUNYIKAN, set()) is None
    assert _sql_body_asing("SELECT * FROM pg_shadow", set()) == "SELECT * FROM pg_shadow"


def test_ringkasan_part_menyebut_baris_detail_bukan_unit_terjual():
    hasil = susun_ringkasan_eksekutif_multi([{
        "id": "part", "title": "Suku Cadang & Sparepart", "row_count": 1,
        "columns": ["jumlah_baris_part", "total_nilai_part"],
        "rows": [[125425, 43106793000]],
    }], "hasil analitik 2023")
    assert "125.425 baris detail part" in hasil
    assert "part terjual" not in hasil


def test_ringkasan_agent_dengan_angka_karangan_diganti_teks_aman():
    ringkasan = _ringkasan_vanna_sdk_aman(
        "berapa omzet servis 2023", "Omzetnya Rp 999 miliar", [[100]], 1)
    assert "999" not in ringkasan
    assert "1 baris" in ringkasan
    assert "999" not in _ringkasan_vanna_sdk_aman(
        "berapa omzet servis 2023", "Omzetnya Rp 999 miliar",
        [[100]], 1, parsial=True)


def test_ringkasan_lengkap_tidak_menyebut_parsial_dari_percobaan_sql_gagal():
    ringkasan = _ringkasan_vanna_sdk_aman(
        "bandingkan servis 20.000 km dan 120.000 km",
        "Hasil parsial: query sebelumnya ditolak verifier.",
        [[9585, 596]], 1, parsial=False)

    assert "parsial" not in ringkasan.lower()
    assert "tabel" in ringkasan.lower()
    assert "semua metrik" not in ringkasan.lower()


def test_vanna_sdk_mengirim_seluruh_baris_dan_mengikat_audit_ke_riwayat(monkeypatch):
    """Baris 11..25 tidak boleh hilang dari chat atau ekspor riwayat."""
    records = [{"nomor": i} for i in range(25)]
    agent = SimpleNamespace(jalankan_satu=AsyncMock(return_value={
        "status": "OK", "sql_final": "SELECT nomor FROM contoh LIMIT 500",
        "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
        "sql_final_kolom": ["nomor"], "sql_final_baris": records,
        "sql_final_cuplikan": records[:10], "sql_final_n_baris": 25,
        "jawaban_teks": "25 baris", "durasi_s": 0.2,
    }))
    messages = []

    async def simpan(_, cid, role, content):
        messages.append((cid, role, content))

    monkeypatch.setattr(vanna_engine, "resolve_tenant", AsyncMock(
        return_value={"tenant_id": 1}))
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"contoh": {}}}, [], False, {}, {})))
    monkeypatch.setattr(vanna_engine, "resolve_ai_config", AsyncMock(
        return_value={"provider": "openai", "model": "test", "api_key": "x"}))
    monkeypatch.setattr(vanna_engine, "_muat_agent_vanna_sdk", lambda: agent)
    monkeypatch.setattr(vanna_engine, "ambil_atau_buat_conversation", AsyncMock(
        return_value=77))
    monkeypatch.setattr(vanna_engine, "simpan_pesan", simpan)
    audit = AsyncMock(return_value=91)
    monkeypatch.setattr(vanna_engine, "tulis_audit", audit)

    async def get_pool(_):
        return object()

    core_pool = SimpleNamespace(fetchrow=AsyncMock(return_value=None))
    result = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        core_pool, SimpleNamespace(get_pool=get_pool),
        {"user_id": 5, "username": "tester01"},
        "tampilkan 25 nomor", "TST_01"))

    assert len(result["rows"]) == 25
    assert result["rows"][-1] == [24]
    assert result["row_count"] == 25
    assert result["truncated"] is False
    assert result["query_id"] == 91
    assert json.loads(messages[-1][2])["query_id"] == 91
    assert audit.await_args.kwargs["atomic_id"] is True
    evidence = audit.await_args.kwargs["ai_json_filter"]["summary_validation"]
    assert evidence['agent_summary'] == '25 baris'
    assert evidence['decision'] == 'accepted'
    assert 'summary_validation' not in result
    assert 'summary_validation' not in json.loads(messages[-1][2])


def test_vanna_sdk_tidak_menyajikan_kelompok_mekanik_null_sebagai_rincian(monkeypatch):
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
    agent = SimpleNamespace(jalankan_satu=AsyncMock(return_value={
        "status": "OK", "sql_final": sql,
        "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
        "sql_final_kolom": ["mekanik", "jumlah_servis"],
        "sql_final_baris": [{"mekanik": "NULL", "jumlah_servis": 12391}],
        "sql_final_n_baris": 1, "jawaban_teks": "Servis per mekanik.",
        "durasi_s": 1, "tabel_final": ["srvt_wo", "srvt_wodetail"],
    }))
    monkeypatch.setattr(vanna_engine, "resolve_tenant", AsyncMock(
        return_value={"tenant_id": 1}))
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"srvt_wo": {}, "srvt_wodetail": {}}}, [], False, {}, {})))
    monkeypatch.setattr(vanna_engine, "resolve_ai_config", AsyncMock(
        return_value={"provider": "openai", "model": "test", "api_key": "x"}))
    monkeypatch.setattr(vanna_engine, "_muat_agent_vanna_sdk", lambda: agent)
    monkeypatch.setattr(vanna_engine, "ambil_atau_buat_conversation", AsyncMock(
        return_value=77))
    monkeypatch.setattr(vanna_engine, "simpan_pesan", AsyncMock())
    audit = AsyncMock(return_value=92)
    monkeypatch.setattr(vanna_engine, "tulis_audit", audit)

    async def get_pool(_):
        return object()

    result = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        SimpleNamespace(fetchrow=AsyncMock(return_value=None)),
        SimpleNamespace(get_pool=get_pool),
        {"user_id": 5, "username": "tester01"},
        "laporan jumlah servis per mekanik tahun 2025", "TST_01"))

    assert result["rows"] == [] and result["row_count"] == 0
    assert result["is_partial"] is True
    assert result["result_quality"] == "dimension_data_unavailable"
    assert result["excluded_placeholder_rows"] == 1
    assert "mekanik" in result["ringkasan"]
    assert "Kelompok kosong" in result["ringkasan"]
    assert audit.await_args.kwargs["status"] == "error"
    assert "kosong atau belum dipetakan" in audit.await_args.kwargs["error_message"]
    assert audit.await_args.kwargs["ai_json_filter"]["dimensions"] == ["mekanik"]


def test_vanna_sdk_mengembalikan_penolakan_intent_sebagai_sqlguarderror(monkeypatch):
    agent = SimpleNamespace(jalankan_satu=AsyncMock(return_value={
        "status": "DITOLAK", "sql_final": "",
        "jumlah_lolos_verifier": 0, "jumlah_sql_dieksekusi": 0,
        "jumlah_sql_dicek_verifier": 1, "jumlah_ditolak_verifier": 1,
        "sql_ditolak": [{
            "gate": "intent",
            "reason": "hasil harus tetap dibatasi pada tahun 2025 yang diminta",
        }],
        "durasi_s": 1,
        "durasi_tahap": {"total_ms": 1000, "llm_ms": 700,
                          "llm_calls": 2, "verifier_ms": 20},
    }))
    monkeypatch.setattr(vanna_engine, "resolve_tenant", AsyncMock(
        return_value={"tenant_id": 1}))
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"srvt_wo": {}}}, [], False, {}, {})))
    monkeypatch.setattr(vanna_engine, "resolve_ai_config", AsyncMock(
        return_value={"provider": "test", "model": "test", "api_key": "x"}))
    monkeypatch.setattr(vanna_engine, "_muat_agent_vanna_sdk", lambda: agent)
    audit = AsyncMock(return_value=93)
    monkeypatch.setattr(vanna_engine, "tulis_audit", audit)

    async def get_pool(_):
        return object()

    with pytest.raises(vanna_engine.SqlGuardError, match=r"verifier menolak \(gate intent\)"):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            SimpleNamespace(fetchrow=AsyncMock(return_value=None)),
            SimpleNamespace(get_pool=get_pool),
            {"user_id": 5, "username": "tester01"},
            "daftar transaksi servis tahun 2025", "TST_01"))

    assert audit.await_args.kwargs["status"] == "error"
    measured_timing = dict(audit.await_args.kwargs["ai_json_filter"]["stage_timing"])
    assert measured_timing.pop("queue_ms") >= 0
    assert measured_timing == {
        "total_ms": 1000, "llm_ms": 700, "llm_calls": 2, "verifier_ms": 20,
    }


def test_preflight_mekanik_kosong_diverifikasi_dan_menghindari_panggilan_ai(monkeypatch):
    schema = {"tables": {
        "srvt_wo": {"columns": [
            {"name": "nomor"}, {"name": "tanggal"}, {"name": "batal"},
        ]},
        "srvt_wodetail": {"columns": [
            {"name": "nomor_wo"}, {"name": "kode_mekanik"},
        ]},
    }}
    verifier = AsyncMock(return_value={
        "verdict": {"ok": True},
        "result": {"rows": [], "row_count": 0, "duration_ms": 8},
    })
    monkeypatch.setattr(vanna_engine, "verify_and_execute", verifier)
    probe = asyncio.run(vanna_engine._preflight_mekanik_terisi(
        object(), schema, [], "laporan jumlah servis per mekanik tahun 2025"))

    assert probe["available"] is False
    assert probe["duration_ms"] == 8
    assert "EXTRACT(YEAR FROM w.tanggal)" in probe["sql"]
    assert verifier.await_args.kwargs["params"] == [2025]
    assert verifier.await_args.kwargs["row_cap"] == 1


def test_preflight_mekanik_mengenali_nilai_di_rincian_faktur(monkeypatch):
    schema = {"tables": {
        "srvt_faktur": {"columns": [{"name": name} for name in (
            "nomor", "tanggal", "batal")]},
        "srvt_fakturdetail": {"columns": [{"name": name} for name in (
            "nomor_faktur", "kode_mechanic", "nama_mechanic")]},
        "srvm_mechanic": {"columns": [{"name": "kode"}, {"name": "nama"}]},
    }}
    verifier = AsyncMock(return_value={
        "verdict": {"ok": True},
        "result": {"rows": [{"exists": 1}], "row_count": 1, "duration_ms": 5},
    })
    monkeypatch.setattr(vanna_engine, "verify_and_execute", verifier)

    probe = asyncio.run(vanna_engine._preflight_mekanik_terisi(
        object(), schema, [], "laporan jumlah servis per mekanik tahun 2025"))

    assert probe["available"] is True
    assert "srvt_fakturdetail AS fd" in probe["sql"]
    assert "fd.nomor_faktur = f.nomor" in probe["sql"]
    assert "fd.nama_mechanic" in probe["sql"]
    assert verifier.await_args.kwargs["params"] == [2025]


def test_preflight_mekanik_mengenali_kolom_di_header_wo(monkeypatch):
    schema = {"tables": {
        "srvt_wo": {"columns": [{"name": name} for name in (
            "nomor", "tanggal", "batal", "kode_mechanic")]},
    }}
    verifier = AsyncMock(return_value={
        "verdict": {"ok": True},
        "result": {"rows": [{"exists": 1}], "row_count": 1, "duration_ms": 5},
    })
    monkeypatch.setattr(vanna_engine, "verify_and_execute", verifier)

    probe = asyncio.run(vanna_engine._preflight_mekanik_terisi(
        object(), schema, [], "laporan servis per mekanik tahun 2025"))

    assert probe["available"] is True
    assert "w.kode_mechanic" in probe["sql"]
    assert verifier.await_args.kwargs["params"] == [2025]


def test_preflight_mekanik_tetap_memeriksa_transaksi_jika_master_ada(monkeypatch):
    schema = {"tables": {
        "srvt_wo": {"columns": [{"name": name} for name in (
            "nomor", "tanggal", "batal")]},
        "srvt_wodetail": {"columns": [{"name": name} for name in (
            "nomor_wo", "kode_mekanik")]},
        "srvt_faktur": {"columns": [{"name": name} for name in (
            "nomor", "tanggal", "batal", "kode_mechanic")]},
        "srvt_fakturdetail": {"columns": [{"name": name} for name in (
            "nomor_faktur", "kode_mechanic", "nama_mechanic")]},
        "srvm_mechanic": {"columns": [{"name": "kode"}, {"name": "nama"}]},
    }}
    verifier = AsyncMock()
    monkeypatch.setattr(vanna_engine, "verify_and_execute", verifier)
    verifier.return_value = {
        "verdict": {"ok": True},
        "result": {"rows": [], "row_count": 0, "duration_ms": 7},
    }

    probe = asyncio.run(vanna_engine._preflight_mekanik_terisi(
        object(), schema, [], "laporan servis per mekanik tahun 2025"))

    assert probe["available"] is False
    assert "srvt_faktur AS f" in probe["sql"]
    assert "f.kode_mechanic" in probe["sql"]
    assert "srvt_fakturdetail AS fd" in probe["sql"]
    assert "UNION ALL" in probe["sql"]
    assert verifier.await_args.kwargs["params"] == [2025]


def test_preflight_mekanik_skip_jika_tidak_ada_pemetaan_transaksi(monkeypatch):
    schema = {"tables": {
        "srvm_mechanic": {"columns": [{"name": "kode"}, {"name": "nama"}]},
    }}
    verifier = AsyncMock()
    monkeypatch.setattr(vanna_engine, "verify_and_execute", verifier)

    probe = asyncio.run(vanna_engine._preflight_mekanik_terisi(
        object(), schema, [], "laporan servis per mekanik tahun 2025"))

    assert probe is None
    verifier.assert_not_awaited()


def test_fanout_menyembunyikan_tab_dimensi_yang_hanya_berisi_placeholder(monkeypatch):
    sql_service = (
        "SELECT CASE WHEN d.kode_mekanik IS NULL THEN 'NULL' "
        "ELSE d.kode_mekanik END AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvt_wo w JOIN srvt_wodetail d ON d.nomor_wo = w.nomor "
        "GROUP BY CASE WHEN d.kode_mekanik IS NULL THEN 'NULL' "
        "ELSE d.kode_mekanik END"
    )

    def hasil(_cfg, _prompt, idx, _schema, **_kwargs):
        if idx == 0:
            return {
                "status": "OK", "sql_final": sql_service,
                "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
                "sql_final_kolom": ["mekanik", "jumlah_servis"],
                "sql_final_baris": [{"mekanik": "NULL", "jumlah_servis": 12}],
                "sql_final_n_baris": 1,
            }
        return {
            "status": "OK", "sql_final": "SELECT 'M1' AS model, 9 AS unit_terjual, 10 AS total_omzet LIMIT 500",
            "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
            "sql_final_kolom": ["model", "unit_terjual", "total_omzet"],
            "sql_final_baris": [{"model": "M1", "unit_terjual": 9, "total_omzet": 10}],
            "sql_final_n_baris": 1,
        }

    _, manager = _siapkan_vanna_fanout(monkeypatch, hasil)
    result = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(), manager, {"user_id": 5, "username": "tester01"},
        "bandingkan servis per mekanik dan penjualan per model tahun 2024", "TST_01"))

    assert result["is_partial"] is True
    assert [tab["id"] for tab in result["tabs"]] == ["sub_mobil"]
    failure, = result["tab_gagal"]
    assert failure["id"] == "sub_servis"
    assert "mekanik" in failure["error"]
    audit_filter = vanna_engine.tulis_audit.await_args.kwargs["ai_json_filter"]
    assert audit_filter["tab_failures"][0]["kind"] == "dimension_data_unavailable"
    assert audit_filter["tab_failures"][0]["reason"] == (
        "nilai dimensi kosong/tidak terpetakan: mekanik")


def test_vanna_sdk_memory_approved_tetap_memanggil_agent(monkeypatch):
    from test_vanna_conversation import setup_engine
    result_agent = {"status": "OK", "sql_final": "SELECT total FROM contoh LIMIT 500",
        "sql_final_kolom": ["total"], "sql_final_baris": [{"total": 100}],
        "sql_final_n_baris": 1, "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
        "jawaban_teks": "Total 100"}
    agent, manager = setup_engine(monkeypatch, result_agent)
    pool = SimpleNamespace(fetchrow=AsyncMock(return_value={
        "id": 17, "sql": "SELECT 999 FROM contoh", "ringkasan": "Total 999"}))
    result = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(pool, manager,
        {"user_id": 5, "username": "tester01"}, "berapa total", "TST_01"))
    assert result["source"] == "vanna"
    assert result["rows"] == [[100]]
    pool.fetchrow.assert_not_awaited()
    agent.jalankan_satu.assert_awaited_once()


def test_vanna_sdk_menolak_api_type_yang_tidak_didukung(monkeypatch):
    monkeypatch.setattr(vanna_engine, "resolve_tenant", AsyncMock(
        return_value={"tenant_id": 1}))
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"contoh": {}}}, [], False, {}, {})))
    monkeypatch.setattr(vanna_engine, "resolve_ai_config", AsyncMock(
        return_value={"api_type": "gemini", "api_key": "x", "model": "m"}))
    monkeypatch.setattr(vanna_engine, "tulis_audit", AsyncMock())

    async def get_pool(_):
        return object()

    # Anthropic kini didukung (app/services/anthropic_llm.py); yang ditolak
    # adalah tipe API yang tidak dikenali sama sekali.
    with pytest.raises(vanna_engine.AIConfigError, match="Tipe API"):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            SimpleNamespace(fetchval=AsyncMock(return_value=None)), SimpleNamespace(get_pool=get_pool),
            {"user_id": 5, "username": "tester01"},
            "berapa total", "TST_01", conversation_id=10))


@pytest.mark.parametrize("api_type", ["anthropic", "openai"])
def test_vanna_sdk_model_kosong_jadi_galat_konfigurasi(monkeypatch, api_type):
    """Model kosong tidak boleh jatuh ke model default POC provider lain."""
    monkeypatch.setattr(vanna_engine, "resolve_tenant", AsyncMock(
        return_value={"tenant_id": 1}))
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"contoh": {}}}, [], False, {}, {})))
    monkeypatch.setattr(vanna_engine, "resolve_ai_config", AsyncMock(
        return_value={"api_type": api_type, "api_key": "x", "model": "  ",
                      "base_url": "https://api.anthropic.com/v1/messages"}))
    monkeypatch.setattr(vanna_engine, "tulis_audit", AsyncMock())

    async def get_pool(_):
        return object()

    with pytest.raises(vanna_engine.AIConfigError, match="Model AI belum dipilih"):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            SimpleNamespace(fetchval=AsyncMock(return_value=None)), SimpleNamespace(get_pool=get_pool),
            {"user_id": 5, "username": "tester01"},
            "berapa total", "TST_01", conversation_id=10))


def _siapkan_vanna_fanout(monkeypatch, hasil_tab):
    agent = SimpleNamespace(jalankan_satu=AsyncMock(side_effect=hasil_tab))
    monkeypatch.setattr(vanna_engine, "resolve_tenant", AsyncMock(
        return_value={"tenant_id": 1}))
    monkeypatch.setattr(vanna_engine, "_sc_berperan", AsyncMock(
        return_value=({"tables": {"contoh": {}}}, [], False, {}, {})))
    monkeypatch.setattr(vanna_engine, "resolve_ai_config", AsyncMock(
        return_value={"provider": "bynara", "model": "test", "api_key": "x"}))
    monkeypatch.setattr(vanna_engine, "_muat_agent_vanna_sdk", lambda: agent)
    monkeypatch.setattr(vanna_engine, "ambil_atau_buat_conversation", AsyncMock(
        return_value=77))
    monkeypatch.setattr(vanna_engine, "simpan_pesan", AsyncMock())
    monkeypatch.setattr(vanna_engine, "tulis_audit", AsyncMock(return_value=91))

    async def get_pool(_):
        return object()

    return agent, SimpleNamespace(get_pool=get_pool)


def test_fanout_mempertahankan_tab_kosong_yang_sqlnya_sah(monkeypatch):
    def result(_cfg, _prompt, idx, _schema, **_kwargs):
        columns = ["kunjungan_15000km"] if idx == 0 else ["unit_terjual", "total_omzet"]
        return {"status": "OK", "sql_final": "SELECT 1", "jumlah_lolos_verifier": 1,
                "jumlah_sql_dieksekusi": 1, "sql_final_kolom": columns,
                "sql_final_baris": [] if idx == 0 else [{"unit_terjual": 952, "total_omzet": 1}],
                "sql_final_n_baris": 0 if idx == 0 else 1}
    _, manager = _siapkan_vanna_fanout(monkeypatch, result)
    response = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(), manager, {"user_id": 5, "username": "tester01"},
        "servis 15000km vs penjualan pada tahun 2024", "TST_01"))
    assert len(response["tabs"]) == 2
    assert response["tabs"][0]["rows"] == []
    assert response["tabs"][0]["error"] is None
    assert response["tab_gagal"] == []
    assert not response.get("is_partial")


def test_vanna_fanout_mempertahankan_enhancer_dan_tool_kb_eksplisit(monkeypatch):
    def hasil(_cfg, prompt, idx, _schema, **_kwargs):
        columns = [
            ["bulan", "unit_terjual", "total_omzet"],
            ["bulan", "jumlah_kunjungan_wo", "jumlah_faktur_servis", "omzet_faktur_servis"],
            ["bulan", "jumlah_baris_part", "total_nilai_part"],
        ][idx]
        record = {column: 1 for column in columns}
        return {
            "status": "OK", "sql_final": "SELECT 1 AS jumlah LIMIT 500",
            "jumlah_lolos_verifier": 1, "jumlah_sql_dieksekusi": 1,
            "sql_final_kolom": columns, "sql_final_baris": [record],
            "sql_final_n_baris": 1, "durasi_tahap": {
                "total_ms": 1000, "llm_ms": 700, "llm_calls": 1,
                "verifier_ms": 100, "sql_ms": 50,
            },
        }

    agent, manager = _siapkan_vanna_fanout(monkeypatch, hasil)
    result = asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(), manager, {"user_id": 5, "username": "tester01"},
        "hasil analitik 2023", "TST_01"))

    assert result["metode"] == "vanna_sdk_fanout_3s"
    assert [tab["id"] for tab in result["tabs"]] == ["unit", "service", "part"]
    assert all(call.kwargs["kb_tool_enabled"] is True
               for call in agent.jalankan_satu.await_args_list)


def test_vanna_fanout_provider_503_dilaporkan_gangguan_provider(monkeypatch):
    def gagal_provider(*_args, **_kwargs):
        return {
            "status": "PROVIDER_UNAVAILABLE: HTTP 503",
            "provider_unavailable": True,
            "provider_status_code": 503,
            "jumlah_lolos_verifier": 0,
            "jumlah_sql_dieksekusi": 0,
        }

    _agent, manager = _siapkan_vanna_fanout(monkeypatch, gagal_provider)
    with pytest.raises(vanna_engine.AIProviderUnavailableError,
                       match="gangguan sementara"):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            object(), manager, {"user_id": 5, "username": "tester01"},
            "hasil analitik 2023", "TST_01"))


def test_vanna_fanout_akses_provider_ditolak_tidak_dilaporkan_sebagai_verifier(monkeypatch):
    def akses_ditolak(*_args, **_kwargs):
        return {
            "status": "PROVIDER_ACCESS_DENIED: HTTP 403",
            "provider_access_denied": True,
            "provider_status_code": 403,
            "jumlah_lolos_verifier": 0,
            "jumlah_sql_dieksekusi": 0,
        }

    _agent, manager = _siapkan_vanna_fanout(monkeypatch, akses_ditolak)
    with pytest.raises(vanna_engine.AIConfigError, match="izin akun API"):
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
            object(), manager, {"user_id": 5, "username": "tester01"},
            "berikan laporan perbandingan servis 20000 kilometer vs penjualan 2024",
            "TST_01"))


def test_verifier_mengembalikan_koneksi_pool_segera_setelah_preflight(monkeypatch):
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    conn = SimpleNamespace(execute=AsyncMock())
    pool = SimpleNamespace(
        acquire=AsyncMock(return_value=conn),
        release=AsyncMock(),
    )

    async def verify(_sql, _schema, factory, **_kwargs):
        assert await factory() is conn
        return {"ok": True, "gate": None, "reason": None, "detail": {}}

    monkeypatch.setattr("app.services.query_verifier.verify_query", verify)
    verifier = agent_module.PenghubungVerifier(
        {}, {"tables": {"contoh": {}}}, tenant_pool=pool)

    result = asyncio.run(verifier.verifikasi("SELECT 1"))

    assert result["ok"] is True
    pool.acquire.assert_awaited_once()
    pool.release.assert_awaited_once_with(conn)
    assert verifier._conn is None
    assert verifier._conn_dari_pool is False


def test_panggilan_llm_vanna_sinkron_tidak_memblokir_event_loop():
    import threading

    agent_module = vanna_engine._muat_agent_vanna_sdk()
    mulai, lepas = threading.Event(), threading.Event()

    class LlmSinkronDiDalamCoroutine:
        async def send_request(self, request):
            # Blok sinkron yang hanya lepas atas perintah tes: tidak bergantung pada durasi sleep.
            mulai.set()
            assert lepas.wait(5), "tes tidak melepas panggilan"
            return request

    async def skenario():
        task = asyncio.create_task(
            agent_module.panggil_llm_vanna_nonblocking(
                LlmSinkronDiDalamCoroutine(), "response"))
        # Event loop tetap berjalan selama panggilan sinkron tertahan: berarti ia ada di worker thread.
        for _ in range(5000):
            if mulai.is_set():
                break
            await asyncio.sleep(0.001)
        assert mulai.is_set() and not task.done(), "panggilan sync harus berjalan di worker thread"
        lepas.set()
        return await task

    assert asyncio.run(skenario()) == "response"


def test_verifier_menolak_foreman_yang_diberi_alias_mekanik_sebelum_db(monkeypatch):
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    pool = SimpleNamespace(acquire=AsyncMock(), release=AsyncMock())
    verifier = agent_module.PenghubungVerifier(
        {}, {"tables": {}}, tenant_pool=pool,
        result_shape_question="laporan servis per mekanik tahun 2025",
    )
    sql = (
        "SELECT w.nama_foreman AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvt_wo w WHERE EXTRACT(YEAR FROM w.tanggal) = 2025 "
        "GROUP BY w.nama_foreman"
    )

    result = asyncio.run(verifier.verifikasi(sql))

    assert result["ok"] is False
    assert result["gate"] == "intent"
    assert "dimensi 'mekanik'" in result["reason"]
    pool.acquire.assert_not_awaited()


def test_verifier_menolak_nama_mekanik_tanpa_kunci_unik_sebelum_db():
    agent_module = vanna_engine._muat_agent_vanna_sdk()
    pool = SimpleNamespace(acquire=AsyncMock(), release=AsyncMock())
    verifier = agent_module.PenghubungVerifier(
        {}, {"tables": {}}, tenant_pool=pool,
        result_shape_question="laporan servis per mekanik tahun 2025",
    )
    sql = (
        "SELECT m.nama AS mekanik, COUNT(*) AS jumlah_servis "
        "FROM srvm_mechanic m WHERE EXTRACT(YEAR FROM f.tanggal) = 2025 "
        "GROUP BY m.nama"
    )

    result = asyncio.run(verifier.verifikasi(sql))

    assert result["ok"] is False
    assert result["gate"] == "intent"
    assert "kode mekanik" in result["reason"]
    pool.acquire.assert_not_awaited()


@pytest.mark.parametrize('multi',[False,True])
def test_current_data_after_provider_error_remains_visible_as_incomplete(monkeypatch,multi):
    from app.services.query_failure import failure
    marker={'origin':'current_request','data_available':True,'answer_complete':False,
            'narrative_complete':False,'reason':'provider_failure_after_sql','cleanup_completed':True}
    def result(_cfg,_prompt,idx,_schema,**_kwargs):
        return {'status':'ERROR: LLM call failed' if idx==0 else 'OK',
                'failure':failure('provider_failure','provider','provider',sql_executed=True) if idx==0 else None,
                **({'answer_completion':marker} if idx==0 else {}),
                'sql_final':'SELECT 8 AS jumlah_unit LIMIT 500','sql_final_kolom':['jumlah_unit'],
                'sql_final_baris':[{'jumlah_unit':8}],'sql_final_n_baris':1,
                'jumlah_lolos_verifier':1,'jumlah_sql_dieksekusi':1,'durasi_s':1}
    agent,manager=_siapkan_vanna_fanout(monkeypatch,result)
    monkeypatch.setattr(vanna_engine.settings,'vanna_answer_checks_enabled',False)
    question='Jumlah unit penjualan dan pembelian 2024' if multi else 'Jumlah unit penjualan 2024'
    response=asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(),manager,{'user_id':5,'username':'tester01'},question,'TST_01'))
    assert response['is_partial'] is True
    assert any(p['failure']['code']=='provider_failure' for p in response['failure']['parts'])
    if multi:
        assert len(response['tabs'])==2 and response['tab_gagal']==[]
        shown=next(t for t in response['tabs'] if t.get('answer_completion'))
    else:shown=response
    assert shown['rows']==[[8]] and shown['answer_completion']==marker
    assert 'belum selesai' in shown['ringkasan']
    # Tab 0 kini dicoba sekali lagi sebelum menyerah (kegagalan provider sesudah
    # SQL bersifat transien); hasil error tetap dipertahankan bila ulangan gagal.
    assert agent.jalankan_satu.await_count==(3 if multi else 1)
    assert vanna_engine.tulis_audit.await_args.kwargs['status']=='error'


@pytest.mark.parametrize('multi',[False,True])
def test_supporting_failure_preserves_main_data_and_partial_status(monkeypatch,multi):
    from app.services.query_failure import failure
    def result(_cfg,_prompt,idx,_schema,**_kwargs):
        return {'status':'PARTIAL' if idx==0 else 'OK',
                'failure':failure('partial_result','supporting_query','vanna',sql_executed=True,cause='supporting_query_failed') if idx==0 else None,
                'sql_final':'SELECT 8 AS jumlah_unit LIMIT 500','sql_final_kolom':['jumlah_unit'],
                'sql_final_baris':[{'jumlah_unit':8}],'sql_final_n_baris':1,
                'jumlah_lolos_verifier':1,'jumlah_sql_dieksekusi':1,'durasi_s':1}
    monkeypatch.setattr(vanna_engine.settings,'vanna_answer_checks_enabled',False)
    _,manager=_siapkan_vanna_fanout(monkeypatch,result)
    question='Jumlah unit penjualan dan pembelian 2024' if multi else 'Jumlah unit penjualan 2024'
    response=asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(
        object(),manager,{'user_id':5,'username':'tester01'},question,'TST_01'))
    assert response['is_partial'] is True
    shown=response['tabs'][0] if multi else response
    assert shown['rows']==[[8]]
    assert shown['failure']['cause']=='supporting_query_failed'
    assert vanna_engine.tulis_audit.await_args.kwargs['status']=='error'


@pytest.mark.parametrize('multi',[False,True])
def test_invalid_tool_arguments_are_not_called_sql_rejections_in_single_or_fanout(monkeypatch,multi):
    from app.services.query_failure import failure
    from app.services.conversation_intent import VannaOutputError
    def result(_cfg,_prompt,idx,_schema,**_kwargs):
        return {'status':'ERROR: Invalid tool arguments','failure':failure('generation_failure','tool_arguments','tool_protocol',
            sql_executed=False,cause='invalid_tool_arguments'),'sql_final':None,'jumlah_lolos_verifier':0,
            'jumlah_sql_dieksekusi':0,'durasi_s':1,'durasi_tahap':{'tool_rejections':[{'kind':'arguments','tool':'run_sql','reason':'JSON invalid'}]}}
    _,manager=_siapkan_vanna_fanout(monkeypatch,result)
    question='Jumlah unit penjualan dan pembelian 2024' if multi else 'Jumlah unit penjualan 2024'
    with pytest.raises(VannaOutputError) as caught:
        asyncio.run(vanna_engine.jalankan_mode_vanna_sdk(object(),manager,{'user_id':5,'username':'tester01'},question,'TST_01'))
    assert caught.value.failure_info['cause']=='invalid_tool_arguments'
    assert caught.value.failure_info['sql_executed'] is False
    metadata=vanna_engine.tulis_audit.await_args.kwargs['ai_json_filter']
    assert metadata['failure']['stage']=='tool_arguments'
