"""test_fanout_engine.py — Unit test untuk Mesin Query Fan-Out 3S Dealer Otomotif."""

import pytest
from app.services.fanout_engine import (
    cek_apakah_perlu_fanout,
    cek_apakah_minta_multi_query,
    susun_multi_sql_prompt,
    ekstrak_multi_sql,
    susun_ringkasan_eksekutif_multi,
    cek_apakah_perlu_komparasi,
    susun_tab_komparasi_divisi,
    susun_sql_fanout_analitik_tahunan,
)


def test_cek_apakah_perlu_fanout_penjualan():
    info = cek_apakah_perlu_fanout("berapa total penjualan tahun 2025?")
    assert info is not None
    assert info["category"] == "penjualan"
    assert info["mode"] == "3s"
    domain_ids = [d["id"] for d in info["domains"]]
    assert domain_ids == ["unit", "service", "part"]


def test_analitik_tanpa_domain_memicu_tiga_tab_3s():
    """Permintaan ringkas 'hasil analitik 2023' berarti ringkasan dealer 3S."""
    info = cek_apakah_perlu_fanout("hasil analitik 2023")
    assert info is not None
    assert [d["id"] for d in info["domains"]] == ["unit", "service", "part"]
    route = cek_apakah_minta_multi_query("hasil analitik 2023")
    assert route is not None
    assert [d["id"] for d in route["domains"]] == ["unit", "service", "part"]


def test_sql_analitik_tahunan_deterministik_dengan_filter_dan_join_terpisah():
    route = cek_apakah_minta_multi_query("hasil analitik 2023")
    schema = {"tables": {
        "untt_penjualan": {"columns": [{"name": c} for c in
            ("tanggal", "batal", "retur", "hjakhir")]},
        "srvt_faktur": {"columns": [{"name": c} for c in
            ("tanggal", "nomor_wo", "batal", "grandtotal")]},
        "srvt_wo": {"columns": [{"name": c} for c in
            ("nomor", "batal", "tanggal")]},
        "srvt_wodetail": {"columns": [{"name": c} for c in
            ("nomor_wo", "part")]},
    }}
    result = susun_sql_fanout_analitik_tahunan("hasil analitik 2023", route, schema)
    assert result is not None
    sql = {d["id"]: d["sql"] for d in result["domains"]}
    assert "batal = FALSE AND retur = FALSE" in sql["unit"]
    assert "f.nomor_wo = w.nomor" in sql["service"]
    assert "COUNT(DISTINCT w.nomor)" in sql["service"]
    assert "f.tanggal >= DATE '2023-01-01' AND f.tanggal < DATE '2024-01-01'" in sql["service"]
    assert "srvt_wodetail" not in sql["service"]
    assert "JOIN srvt_wo w ON d.nomor_wo = w.nomor" in sql["part"]
    assert "d.part > 0" in sql["part"]
    assert "w.tanggal >= DATE '2023-01-01' AND w.tanggal < DATE '2024-01-01'" in sql["part"]


def test_sql_analitik_tahunan_fail_closed_jika_skema_kurang_atau_periode_ambigu():
    route = cek_apakah_minta_multi_query("hasil analitik 2023")
    assert susun_sql_fanout_analitik_tahunan("hasil analitik 2023", route, {}) is None
    assert susun_sql_fanout_analitik_tahunan(
        "hasil analitik 2023 vs 2024", route, {"tables": {}}) is None


@pytest.mark.parametrize("question", [
    "bagaimana performa transaksi tahun 2025",
    "tolong tampilkan performa transaksi tahun 2025 secara keseluruhan",
])
def test_performa_transaksi_umum_memicu_tiga_tab_3s(question):
    route = cek_apakah_minta_multi_query(question)
    assert route is not None
    assert [d["id"] for d in route["domains"]] == ["unit", "service", "part"]


def test_performa_transaksi_dengan_domain_spesifik_tetap_single_query():
    assert cek_apakah_minta_multi_query("performa transaksi servis tahun 2025") is None


def test_kondisi_perusahaan_umum_memicu_tiga_tab_3s():
    route = cek_apakah_minta_multi_query(
        "mau tau kondisi perusahaan di tahun 2026 ini gimaan"
    )
    assert route is not None
    assert [d["id"] for d in route["domains"]] == ["unit", "service", "part"]


def test_kata_penjualan_saja_tidak_memicu_multi_query():
    from app.services.fanout_engine import cek_apakah_minta_multi_query

    assert cek_apakah_minta_multi_query("tampilkan penjualan 2025 termasuk yang batal") is None


def test_komparasi_tahun_penjualan_tetap_single_query():
    """Komparasi temporal satu domain tidak berubah menjadi fanout 3S."""
    question = "bandingkan penjualan 2023 vs 2024"
    assert cek_apakah_perlu_fanout(question) is None


def test_cek_apakah_perlu_fanout_stok():
    info = cek_apakah_perlu_fanout("tampilkan sisa stok saat ini")
    assert info is not None
    assert info["category"] == "stok"
    assert info["mode"] == "2s"
    domain_ids = [d["id"] for d in info["domains"]]
    assert domain_ids == ["stok_unit", "stok_part"]


def test_cek_apakah_perlu_fanout_qualifiers_bypass():
    # Pertanyaan spesifik harus me-return None (tidak perlu fanout)
    assert cek_apakah_perlu_fanout("berapa penjualan unit mobil di tahun 2025?") is None
    assert cek_apakah_perlu_fanout("tampilkan stok sparepart kampas rem") is None
    assert cek_apakah_perlu_fanout("siapa 5 customer terbesar?") is None


def test_susun_multi_sql_prompt():
    info = cek_apakah_perlu_fanout("berapa performa transaksi tahun 2025?")
    prompt = susun_multi_sql_prompt("berapa performa transaksi tahun 2025?", info, "DDL Context...")
    assert "unit" in prompt
    assert "service" in prompt
    assert "part" in prompt
    assert "JSON" in prompt
    assert "Do NOT add long NOT ILIKE lists" in prompt
    assert "space, an opening parenthesis, or the start of the value" in prompt


def test_filter_km_ringkas_di_bawah_budget_ast_llm():
    """Filter KM fanout memakai batas token agar tak butuh daftar negasi panjang."""
    from sqlglot import parse_one
    from app.services.sql_guard import _kedalaman_ast

    sql = """
        SELECT COUNT(DISTINCT w.nomor)
        FROM srvt_wo w
        JOIN (
            SELECT DISTINCT d.nomor_wo
            FROM srvt_wodetail d
            WHERE (d.nama_tasklist ILIKE '% 5.000%'
                OR d.nama_tasklist ILIKE '5.000%'
                OR d.nama_tasklist ILIKE '%(5.000%'
                OR d.nama_tasklist ILIKE '% 5K%'
                OR d.nama_tasklist ILIKE '5K%'
                OR d.nama_tasklist ILIKE '%(5K)%'
                OR d.nama_tasklist ILIKE '% 5000%'
                OR d.nama_tasklist ILIKE '5000%')
        ) km ON km.nomor_wo = w.nomor
        WHERE w.batal = false
    """
    tree = parse_one(sql, read="postgres")
    assert _kedalaman_ast(tree) <= 25


def test_hint_servis_larang_exists_wajibkan_join():
    """Insiden live: LLM menulis EXISTS(tasklist) -> verifier menolak ->
    tab servis hilang. Hint wajib mengarahkan JOIN eksplisit."""
    from app.services.fanout_engine import ENTITY_TAXONOMY
    hint = ENTITY_TAXONOMY["servis"]["hint"]
    assert "JOIN" in hint
    assert "EXISTS" in hint
    assert "nama_tasklist" in hint


def test_ekstrak_multi_sql_valid_json():
    raw_output = """Here are the queries:
```json
{
  "unit": "SELECT count(*) FROM untt_penjualan WHERE batal = false;",
  "service": "SELECT sum(total_biaya) FROM womt_wo WHERE batal = false;",
  "part": "SELECT sum(total_harga) FROM womt_wopart;"
}
```
Hope this helps!"""
    res = ekstrak_multi_sql(raw_output, ["unit", "service", "part"])
    assert res["unit"] == "SELECT count(*) FROM untt_penjualan WHERE batal = false"
    assert res["service"] == "SELECT sum(total_biaya) FROM womt_wo WHERE batal = false"
    assert res["part"] == "SELECT sum(total_harga) FROM womt_wopart"


def test_ekstrak_multi_sql_fallback_regex():
    raw_output = 'Result: {"unit": "SELECT 1", "service": "SELECT 2", "part": "SELECT 3"}'
    res = ekstrak_multi_sql(raw_output, ["unit", "service", "part"])
    assert res["unit"] == "SELECT 1"
    assert res["service"] == "SELECT 2"
    assert res["part"] == "SELECT 3"


def test_susun_ringkasan_eksekutif_multi():
    domain_results = [
        {
            "title": "Unit Kendaraan",
            "columns": ["total_unit", "total_omzet"],
            "rows": [[2270, 452800000000.0]],
        },
        {
            "title": "Jasa Servis Bengkel",
            "columns": ["total_pkb", "total_pendapatan"],
            "rows": [[14200, 18400000000.0]],
        },
        {
            "title": "Suku Cadang",
            "columns": ["total_item", "total_penjualan"],
            "rows": [[48900, 26100000000.0]],
        }
    ]
    summary = susun_ringkasan_eksekutif_multi(domain_results, "performa 2025")
    assert "Unit Kendaraan" in summary
    assert "Jasa Servis Bengkel" in summary
    assert "Suku Cadang" in summary
    assert "Rp 452,8 Miliar" in summary
    assert "Rp 18,4 Miliar" in summary
    assert "Rp 26,1 Miliar" in summary


def test_cek_apakah_perlu_komparasi():
    assert cek_apakah_perlu_komparasi("Bandingkan performa antar divisi tahun ini") is True
    assert cek_apakah_perlu_komparasi("Komparasi omzet unit vs servis") is True
    assert cek_apakah_perlu_komparasi("Berapa kontribusi masing-masing divisi?") is True
    assert cek_apakah_perlu_komparasi("Berapa total penjualan tahun 2025?") is False


def test_susun_tab_komparasi_divisi():
    domain_results = [
        {
            "id": "unit",
            "title": "Unit Kendaraan",
            "columns": ["bulan", "jumlah_unit_terjual", "total_omzet_unit"],
            "rows": [["2026-06", 3, 900_000_000]],
            "row_count": 1,
            "raw_records": [{"bulan": "2026-06", "jumlah_unit_terjual": 3, "total_omzet_unit": 900_000_000}],
            "sql": "SELECT ... untt_penjualan",
            "error": None
        },
        {
            "id": "service",
            "title": "Jasa Servis Bengkel",
            "columns": ["bulan", "jumlah_pkb", "total_pendapatan_jasa"],
            "rows": [["2026-06", 10, 100_000_000]],
            "row_count": 1,
            "raw_records": [{"bulan": "2026-06", "jumlah_pkb": 10, "total_pendapatan_jasa": 100_000_000}],
            "sql": "SELECT ... srvt_wo",
            "error": None
        }
    ]
    komparasi = susun_tab_komparasi_divisi(domain_results, "Bandingkan performa antar divisi")
    assert komparasi is not None
    assert komparasi["id"] == "komparasi"
    assert komparasi["title"] in ("Ringkasan Komparasi", "Komparasi Antar Divisi")
    assert "kategori" in komparasi["columns"] or "divisi" in komparasi["columns"]
    assert "total_omzet" in komparasi["columns"]
    assert "kontribusi_omzet" in komparasi["columns"]
    assert len(komparasi["rows"]) == 2
    # Cek kontribusi persentase
    unit_row = next(r for r in komparasi["rows"] if r[0] == "Unit Kendaraan")
    assert unit_row[1] == 3
    assert unit_row[2] == 900_000_000
    assert unit_row[3] == "90,0%"

    serv_row = next(r for r in komparasi["rows"] if r[0] == "Jasa Servis Bengkel")
    assert serv_row[1] == 10
    assert serv_row[2] == 100_000_000
    assert serv_row[3] == "10,0%"


def test_cek_apakah_minta_multi_query_dan_single():
    from app.services.fanout_engine import cek_apakah_minta_multi_query
    # Kueri multi-laporan eksplisit
    multi_res = cek_apakah_minta_multi_query("tampilkan 5 mobil terlaris dan 5 pelanggan teratas")
    assert multi_res is not None
    assert len(multi_res["domains"]) == 2
    titles = [d["title"] for d in multi_res["domains"]]
    assert "5 Mobil Terlaris" in titles
    assert "5 Pelanggan Teratas" in titles

    # Kueri data tunggal tidak boleh terpicu multi-query
    assert cek_apakah_minta_multi_query("berapa total penjualan tahun 2025?") is None
    assert cek_apakah_minta_multi_query("tampilkan sisa stok saat ini") is None
    assert cek_apakah_minta_multi_query("penjualan mobil honda dan toyota") is None
    # Komparasi temporal satu topik DUA tahun tetap single (bukan fanout)
    assert cek_apakah_minta_multi_query("bandingkan penjualan 2024 vs 2025") is None
    assert cek_apakah_minta_multi_query("bandingkan servis tahun 2023 vs 2024") is None


def test_multi_query_preposisi_komparasi_terhadap_vs():
    """Insiden live: 'perbandingan service 20000km terhadap penjualan
    tahun 2024' dibajak deterministik satu-topik (tahun 2023 vs 2024)
    karena 'terhadap' bukan pemisah. Lintas 2 entitas -> fanout duluan."""
    from app.services.fanout_engine import cek_apakah_minta_multi_query
    for q in [
        "perbandingan service 20000km terhadap penjualan tahun 2024",
        "bandingkan servis terhadap penjualan tahun 2024",
        "perbandingan penjualan vs servis tahun 2024",
        "komparasi unit dibandingkan bengkel tahun 2025",
    ]:
        res = cek_apakah_minta_multi_query(q)
        assert res is not None, q
        ids = {d["id"] for d in res["domains"]}
        assert len(ids) >= 2, (q, ids)


def test_multi_query_komparasi_tanpa_konektor():
    """Insiden live: 'data perbandingan servis 20000km penjualan 2024'.

    Dua topik ditempelkan TANPA konektor ('terhadap'/'vs'/'dan'), sehingga
    regex lama tidak melihat pemisah apa pun -> query jatuh ke satu query LLM
    monolitik -> ditolak verifier (kedalaman AST). Harus fanout 2 domain.
    """
    from app.services.fanout_engine import cek_apakah_minta_multi_query
    for q in [
        "data perbandingan servis 20000km penjualan 2024",
        "perbandingan data servis 10000km penjualan 2025",
        "bandingkan omzet servis dan penjualan unit 2024",
    ]:
        res = cek_apakah_minta_multi_query(q)
        assert res is not None, q
        ids = [d["id"] for d in res["domains"]]
        assert len(set(ids)) >= 2, (q, ids)

    # Pertanyaan insiden: servis + penjualan unit, keduanya hadir sebagai tab.
    insiden = cek_apakah_minta_multi_query(
        "data perbandingan servis 20000km penjualan 2024")
    assert {d["id"] for d in insiden["domains"]} == {"sub_servis", "sub_mobil"}
    assert insiden["category"] == "multi_request"


def test_multi_query_konjungsi_tanpa_komparasi_tetap_utuh():
    """Kontrol negatif: 'dan' pada SATU entitas tidak boleh jadi 2 tab."""
    from app.services.fanout_engine import cek_apakah_minta_multi_query
    assert cek_apakah_minta_multi_query("penjualan mobil honda dan toyota") is None
    assert cek_apakah_minta_multi_query("tampilkan sisa stok saat ini") is None


def test_taxonomy_omzet_bukan_mobil():
    """Bug taxonomy: 'omzet'/'omset' metrik lintas domain, BUKAN sinonim mobil.

    Sebelum fix, pattern entitas 'mobil' memuat 'omzet|omset' sehingga
    "bandingkan omzet servis dan penjualan unit 2024" memetakan potongan
    "omzet" ke mobil dan menempelkan sisa frasa milik unit ke tab servis
    ("servis dan penjualan unit 2024"). Fallback segmentasi berdampingan
    c800a7e menutupi gejalanya (tetap 2 tab), tetapi akar pemetaannya salah:
    "omzet servis" bukan mobil. Karena itu pattern-nya diuji langsung, bukan
    hanya jumlah tab-nya.
    """
    from app.services.fanout_engine import (
        ENTITY_TAXONOMY, cocokkan_entitas_per_bagian,
        cek_apakah_minta_multi_query)

    pola_mobil = " ".join(ENTITY_TAXONOMY["mobil"]["patterns"])
    assert "omzet" not in pola_mobil and "omset" not in pola_mobil

    cocok = cocokkan_entitas_per_bagian(
        "bandingkan omzet servis dan penjualan unit 2024")
    assert [ent for _, ent in cocok] == ["servis", "mobil"], cocok
    segmen_servis = next(potong for potong, ent in cocok if ent == "servis")
    segmen_mobil = next(potong for potong, ent in cocok if ent == "mobil")
    assert "omzet" in segmen_servis and "servis" in segmen_servis
    assert "servis" not in segmen_mobil and "unit" in segmen_mobil

    # Perilaku end-to-end: 2 tab dengan topik yang benar.
    hasil = cek_apakah_minta_multi_query(
        "bandingkan omzet servis dan penjualan unit 2024")
    assert hasil is not None
    ids = [d["id"] for d in hasil["domains"]]
    assert ids == ["sub_servis", "sub_mobil"], ids
    judul = {d["id"]: d["title"] for d in hasil["domains"]}
    assert judul["sub_servis"] == "Pendapatan Servis Bengkel"
    assert "Penjualan Mobil" in judul["sub_mobil"]

    # 'omzet' tidak boleh dipindahkan ke entitas lain (domain-neutral):
    # kualifier domain yang menentukan, bukan kata metriknya.
    for ent, data in ENTITY_TAXONOMY.items():
        pola = " ".join(data["patterns"])
        assert "omzet" not in pola and "omset" not in pola, ent

    # Kasus yang dulu kehilangan tab servis sepenuhnya (fallback memberi
    # mobil + sparepart, "omzet servis" hilang sama sekali).
    lain = cek_apakah_minta_multi_query("bandingkan omzet servis dengan stok part")
    assert lain is not None
    assert {d["id"] for d in lain["domains"]} == {"sub_servis", "sub_sparepart"}


def test_taxonomy_omzet_tidak_mengubah_komparasi_berdampingan_c800a7e():
    """Regresi c800a7e: frasa berdampingan tanpa konektor tetap 2 tab."""
    from app.services.fanout_engine import (
        _segmen_per_kemunculan_entitas, cek_apakah_minta_multi_query,
        cek_apakah_perlu_komparasi)
    assert _segmen_per_kemunculan_entitas(
        "data perbandingan servis 20000km penjualan 2024"
    ) == [("servis 20000km", "servis"), ("penjualan 2024", "mobil")]
    assert cek_apakah_perlu_komparasi(
        "data perbandingan servis 20000km penjualan 2024") is True
    assert cek_apakah_perlu_komparasi(
        "bandingkan omzet servis dan penjualan unit 2024") is True
    assert cek_apakah_perlu_komparasi("perbandingan penjualan 2024 vs 2025") is False


def test_smart_context_note_tahun_berjalan():
    domain_results = [
        {
            "title": "Unit Kendaraan",
            "columns": ["bulan", "jumlah_unit", "omzet"],
            "rows": [["2026-06", 3, 944900000]],
            "row_count": 1
        }
    ]
    summary = susun_ringkasan_eksekutif_multi(domain_results, "Bandingkan performa antar divisi tahun ini")
    assert "Catatan Analitik" in summary
    assert "2026" in summary
    assert "2025 atau 2024" in summary


def test_column_classification_rules():
    from app.services.fanout_engine import _is_column_qty, _is_column_money
    assert _is_column_qty("volume_unit_terjual") is True
    assert _is_column_money("volume_unit_terjual") is False

    assert _is_column_qty("omzet_penjualan_unit") is False
    assert _is_column_money("omzet_penjualan_unit") is True

    assert _is_column_qty("kuantiti_part_terjual") is True
    assert _is_column_money("kuantiti_part_terjual") is False

    assert _is_column_qty("total_penjualan_part") is False
    assert _is_column_money("total_penjualan_part") is True

    assert _is_column_qty("jumlah_wo_pkb") is True
    assert _is_column_money("jumlah_wo_pkb") is False


def test_multitab_spareparts_and_grammar_cleaning():
    from app.services.fanout_engine import susun_ringkasan_eksekutif_multi
    domain_results = [
        {
            "id": "unit",
            "title": "Unit Kendaraan",
            "columns": ["jumlah_unit_terjual", "total_omzet_penjualan"],
            "rows": [[350, 69825000000]],
            "raw_records": [{"jumlah_unit_terjual": 350, "total_omzet_penjualan": 69825000000}]
        },
        {
            "id": "servis",
            "title": "Jasa Servis Bengkel",
            "columns": ["jumlah_wo_pkb", "total_pendapatan_servis"],
            "rows": [[13313, 22500000000]],
            "raw_records": [{"jumlah_wo_pkb": 13313, "total_pendapatan_servis": 22500000000}]
        },
        {
            "id": "part",
            "title": "Suku Cadang & Sparepart",
            "columns": ["kuantiti_part_terjual", "total_penjualan_part"],
            "rows": [[117790, 42180000000]],
            "raw_records": [{"kuantiti_part_terjual": 117790, "total_penjualan_part": 42180000000}]
        }
    ]
    summary = susun_ringkasan_eksekutif_multi(domain_results, "bagaimana performa transaksi tahun 2025")
    assert "Rp 117.790" not in summary
    assert "117.790 part terjual" in summary
    assert "350 unit terjual" in summary
    assert "13.313 PKB servis" in summary
    assert "Rp 42,18 Miliar" in summary


def test_susun_tab_komparasi_single_domain_rejected():
    from app.services.fanout_engine import susun_tab_komparasi_divisi
    domain_results = [
        {
            "id": "unit",
            "title": "Unit Kendaraan",
            "columns": ["tahun", "total_unit", "total_omzet"],
            "rows": [[2024, 947, 225713358000]],
            "raw_records": [{"tahun": 2024, "total_unit": 947, "total_omzet": 225713358000}]
        }
    ]
    # Single division should NOT produce a "Komparasi Antar Divisi"
    assert susun_tab_komparasi_divisi(domain_results, "Bandingkan pembelian tahun 2024 vs 2025") is None


def test_susun_ringkasan_rincian_window_aggregation():
    from app.services.fanout_engine import susun_ringkasan_eksekutif_multi
    domain_results = [
        {
            "id": "thn_2023",
            "title": "Rincian Tahun 2023",
            "columns": ["nomor", "tanggal", "nomor_pesanan", "norangka", "hjunit", "diskon", "hjakhir"],
            "rows": [["INV01", "2023-01-01", "PO01", "FRAME01", 165000000, 0, 165000000]] * 50,
            "row_count": 50,
            "total_full_count": 1032,
            "total_full_money": 205884000000.0,
            "raw_records": [{"nomor": f"INV{i}", "hjakhir": 165000000} for i in range(50)],
        },
        {
            "id": "thn_2024",
            "title": "Rincian Tahun 2024",
            "columns": ["nomor", "tanggal", "nomor_pesanan", "norangka", "hjunit", "diskon", "hjakhir"],
            "rows": [["INV02", "2024-01-01", "PO02", "FRAME02", 175000000, 0, 175000000]] * 50,
            "row_count": 50,
            "total_full_count": 952,
            "total_full_money": 189920000000.0,
            "raw_records": [{"nomor": f"INV{i}", "hjakhir": 175000000} for i in range(50)],
        }
    ]
    summary = susun_ringkasan_eksekutif_multi(domain_results, "tampilkan rincian transaksi 2023 dan 2024 terpisah")
    assert "Menampilkan pratinjau 50 transaksi terbaru dari total 1.032 transaksi" in summary
    assert "Total Omzet: Rp 205,88 Miliar" in summary
    assert "Menampilkan pratinjau 50 transaksi terbaru dari total 952 transaksi" in summary
    assert "Total Omzet: Rp 189,92 Miliar" in summary





def test_splitter_n_tiga_entitas_dan_cap():
    from app.services.fanout_engine import (
        cek_apakah_minta_multi_query, cocokkan_entitas_per_bagian,
        MAKS_TAB_FANOUT)
    assert MAKS_TAB_FANOUT == 6
    cocok = cocokkan_entitas_per_bagian(
        "revenue unit, SPK, WO, dan stok part 2025")
    entitas = [e for _, e in cocok]
    assert "mobil" in entitas and "servis" in entitas
    hasil = cek_apakah_minta_multi_query(
        "revenue unit, SPK, WO, dan stok part 2025")
    assert hasil is not None
    assert 2 <= len(hasil["domains"]) <= MAKS_TAB_FANOUT
    ids = [d["id"] for d in hasil["domains"]]
    assert len(ids) == len(set(ids))


def test_splitter_konjungsi_sama_dengan():
    from app.services.fanout_engine import cek_apakah_minta_multi_query
    hasil = cek_apakah_minta_multi_query(
        "kasih tau penjualan sama servis dong")
    assert hasil is not None
    assert {d["id"] for d in hasil["domains"]} == {"sub_mobil", "sub_servis"}

def test_splitter_tanpa_duplikat_entitas():
    from app.services.fanout_engine import cek_apakah_minta_multi_query
    assert cek_apakah_minta_multi_query(
        "tampilkan spk dan wo") is not None
    assert cek_apakah_minta_multi_query(
        "berapa total penjualan tahun 2025 dan lunas?") is None


def test_tab_gagal_fanout_dicatat_bukan_dibuang():
    """Insiden live: tab servis hilang diam-diam + ringkasan klaim seluruh.
    Helper menjamin tiap tab gagal tercatat (id/title/error)."""
    from app.services.vanna_engine import _tab_gagal_fanout
    tabs = [
        {"id": "sub_mobil", "title": "Unit", "row_count": 1,
         "rows": [[1]], "error": None},
        {"id": "sub_servis", "title": "Servis", "row_count": 0,
         "rows": [], "error": "verifier menolak (gate x): y"},
        {"id": "sub_part", "title": "Part", "rows": []},
    ]
    gagal = _tab_gagal_fanout(tabs)
    assert [g["id"] for g in gagal] == ["sub_servis", "sub_part"]
    assert gagal[0]["error"] == "verifier menolak (gate x): y"
    assert gagal[1]["error"] == "tidak ada baris"
    assert _tab_gagal_fanout([]) == []
    semua_ok = [{"id": "a", "row_count": 2, "rows": [[1], [2]]}]
    assert _tab_gagal_fanout(semua_ok) == []


class TestTemporalConsistency:
    """Regresi: temporal filter harus konsisten di semua sub-domain prompt."""

    def test_temporal_tahun_tunggal_injected(self):
        """Insiden live: 'perbandingan service 20000km terhadap penjualan
        tahun 2024' -> sub_servis tidak ada filter 2024. Prompt harus
        menyuntikkan CRITICAL TEMPORAL CONSISTENCY."""
        from app.services.fanout_engine import _ekstrak_temporal_dari_pertanyaan
        rule = _ekstrak_temporal_dari_pertanyaan(
            "perbandingan service 20000km terhadap penjualan tahun 2024"
        )
        assert rule is not None
        assert "2024" in rule
        assert "CRITICAL TEMPORAL CONSISTENCY" in rule
        assert "EVERY sub-domain" in rule

    def test_temporal_dua_tahun(self):
        from app.services.fanout_engine import _ekstrak_temporal_dari_pertanyaan
        rule = _ekstrak_temporal_dari_pertanyaan(
            "bandingkan penjualan 2023 vs 2024"
        )
        assert rule is not None
        assert "2023" in rule
        assert "2024" in rule

    def test_temporal_tanpa_tahun(self):
        from app.services.fanout_engine import _ekstrak_temporal_dari_pertanyaan
        rule = _ekstrak_temporal_dari_pertanyaan(
            "berapa total penjualan unit mobil?"
        )
        assert rule is None

    def test_temporal_tahun_ini(self):
        from app.services.fanout_engine import _ekstrak_temporal_dari_pertanyaan
        rule = _ekstrak_temporal_dari_pertanyaan(
            "berapa performa dealer tahun ini"
        )
        assert rule is not None
        assert "this year" in rule.lower() or "tahun ini" in rule.lower()

    def test_temporal_tahun_lalu(self):
        from app.services.fanout_engine import _ekstrak_temporal_dari_pertanyaan
        rule = _ekstrak_temporal_dari_pertanyaan(
            "performa dealer tahun lalu"
        )
        assert rule is not None
        assert "last year" in rule.lower() or "tahun lalu" in rule.lower()

    def test_prompt_contains_temporal_block(self):
        """Prompt yang dihasilkan susun_multi_sql_prompt harus memuat
        blok temporal jika pertanyaan menyebutkan tahun."""
        info = cek_apakah_perlu_fanout("berapa total penjualan tahun 2024?")
        assert info is not None
        prompt = susun_multi_sql_prompt(
            "berapa total penjualan tahun 2024?", info, "DDL..."
        )
        assert "CRITICAL TEMPORAL CONSISTENCY" in prompt
        assert "2024" in prompt


class TestSeleksiBarisTahunTarget:
    """Regresi: ringkasan harus mengambil baris tahun yang dimaksud user,
    bukan rows[0] (yang bisa berisi tahun terlama)."""

    def test_seleksi_baris_tahun_2024_dari_multi_year(self):
        """Insiden live: rows diurutkan ASC -> rows[0] = 2014 (39 PKB),
        padahal user minta 2024 (1090 PKB)."""
        from app.services.fanout_engine import _seleksi_baris_target
        rows = [
            {"tahun": 2014, "total_pkb": 39},
            {"tahun": 2015, "total_pkb": 120},
            {"tahun": 2023, "total_pkb": 980},
            {"tahun": 2024, "total_pkb": 1090},
            {"tahun": 2025, "total_pkb": 500},
        ]
        selected = _seleksi_baris_target(
            rows, ["tahun", "total_pkb"],
            "perbandingan service 20000km terhadap penjualan tahun 2024"
        )
        assert selected["tahun"] == 2024
        assert selected["total_pkb"] == 1090

    def test_seleksi_baris_list_format(self):
        """Rows dalam format list (bukan dict)."""
        from app.services.fanout_engine import _seleksi_baris_target
        columns = ["tahun", "jumlah_pkb"]
        rows = [
            [2022, 800],
            [2023, 950],
            [2024, 1090],
        ]
        selected = _seleksi_baris_target(
            rows, columns,
            "data servis tahun 2023"
        )
        assert selected == [2023, 950]

    def test_seleksi_baris_tanpa_tahun_fallback_last(self):
        """Tidak ada tahun di pertanyaan -> pakai baris terakhir."""
        from app.services.fanout_engine import _seleksi_baris_target
        rows = [
            {"tahun": 2022, "total": 100},
            {"tahun": 2023, "total": 200},
            {"tahun": 2024, "total": 300},
        ]
        selected = _seleksi_baris_target(rows, ["tahun", "total"], "berapa total servis?")
        assert selected["tahun"] == 2024

    def test_seleksi_baris_single_row(self):
        """Satu baris -> langsung kembalikan."""
        from app.services.fanout_engine import _seleksi_baris_target
        rows = [{"tahun": 2024, "total_pkb": 1090}]
        selected = _seleksi_baris_target(rows, ["tahun", "total_pkb"], "servis 2024")
        assert selected["total_pkb"] == 1090

    def test_ringkasan_eksekutif_memilih_tahun_benar(self):
        """Verifikasi end-to-end: ringkasan eksekutif mengambil data 2024
        bukan 2014 untuk pertanyaan 'tahun 2024'."""
        domain_results = [
            {
                "id": "sub_servis",
                "title": "Jasa Servis Bengkel",
                "columns": ["tahun", "total_pkb_servis"],
                "rows": [
                    {"tahun": 2014, "total_pkb_servis": 39},
                    {"tahun": 2020, "total_pkb_servis": 500},
                    {"tahun": 2024, "total_pkb_servis": 1090},
                ],
                "raw_records": [
                    {"tahun": 2014, "total_pkb_servis": 39},
                    {"tahun": 2020, "total_pkb_servis": 500},
                    {"tahun": 2024, "total_pkb_servis": 1090},
                ],
            }
        ]
        summary = susun_ringkasan_eksekutif_multi(
            domain_results,
            "perbandingan service 20000km terhadap penjualan tahun 2024"
        )
        assert "1.090 PKB servis" in summary
        assert "39 PKB" not in summary


class TestLayer1ServiceRevenueTaxonomyHint:
    """Verifikasi Layer 1: Dealer Service Financial Grounding."""

    def test_service_hint_no_totalestimasibiaya(self):
        """Kolom rusak/kosong totalestimasibiaya dilarang ada di hint servis."""
        from app.services.fanout_engine import ENTITY_TAXONOMY, FANOUT_RULES
        hint_tax = ENTITY_TAXONOMY["servis"]["hint"]
        assert "totalestimasibiaya" not in hint_tax
        # Cek FANOUT_RULES juga
        service_rule = next(d for r in FANOUT_RULES if r["category"] == "penjualan" for d in r["domains"] if d["id"] == "service")
        assert "totalestimasibiaya" not in service_rule["hint"]

    def test_service_hint_real_financial_columns(self):
        """Hint servis wajib: omzet dari grandtotal faktur; rincian tasklist tetap disebut.

        Definisi omzet = SUM(f.grandtotal) (standar akuntansi, sama dengan KB/thesaurus
        dan fix 46e4fc9). Komponen per tasklist (jasa/part/bahan di srvt_wodetail) tetap
        boleh disajikan terpisah — definisi berbeda, bukan sumber omzet.
        """
        from app.services.fanout_engine import ENTITY_TAXONOMY, FANOUT_RULES
        hint = ENTITY_TAXONOMY["servis"]["hint"]
        # Sumber omzet
        assert "COALESCE(SUM(f.grandtotal), 0) AS grand_total_servis" in hint
        assert "SUM(d.jasa + d.part + d.bahan)" not in hint
        # Korelasi tasklist tetap disebut, lengkap dengan nama kolom yang sah
        assert "f.nomor_wo = w.nomor" in hint
        assert "srvt_wodetail" in hint
        assert "jasa/part/bahan" in hint
        assert "COUNT(DISTINCT w.nomor) AS jumlah_pkb_wo" in hint
        assert "EXISTS" in hint

        # Kontrak sama berlaku di hint domain 3S (performa transaksi).
        service_rule = next(d for r in FANOUT_RULES if r["category"] == "penjualan"
                            for d in r["domains"] if d["id"] == "service")
        assert "COALESCE(SUM(f.grandtotal), 0) AS grand_total_servis" in service_rule["hint"]
        assert "SUM(d.jasa + d.part + d.bahan)" not in service_rule["hint"]


class TestLayer2RelationalComparisonParser:
    """Verifikasi Layer 2: Universal Relational Comparison Parser."""

    def test_relational_comparison_regex_expansion(self):
        """Mendeteksi pola gramatikal relasional: 'perbandingan X terhadap Y', 'rasio A dibanding B', dll."""
        assert cek_apakah_perlu_komparasi("perbandingan service 20000km terhadap penjualan tahun 2024") is True
        assert cek_apakah_perlu_komparasi("perbandingan servis terhadap penjualan tahun 2024") is True
        assert cek_apakah_perlu_komparasi("rasio servis dibanding penjualan") is True
        assert cek_apakah_perlu_komparasi("bandingkan penjualan dengan servis bengkel") is True
        assert cek_apakah_perlu_komparasi("proporsi sparepart terhadap unit kendaraan") is True
        assert cek_apakah_perlu_komparasi("komparasi unit dibandingkan bengkel tahun 2025") is True
        assert cek_apakah_perlu_komparasi("perbandingan penjualan vs servis tahun 2024") is True

    def test_single_entity_temporal_guard(self):
        """Komparasi temporal satu topik (2023 vs 2024) TIDAK BOLEH memicu perbandingan antar divisi."""
        assert cek_apakah_perlu_komparasi("bandingkan penjualan 2023 vs 2024") is False
        assert cek_apakah_perlu_komparasi("penjualan 2023 vs 2024") is False
        assert cek_apakah_perlu_komparasi("perbandingan servis 2023 terhadap 2024") is False
        assert cek_apakah_perlu_komparasi("berapa total penjualan tahun 2025?") is False
        assert cek_apakah_perlu_komparasi("tampilkan stok sparepart") is False

    def test_komparasi_tanpa_konektor_dua_entitas(self):
        """Frasa komparasi yang menempelkan 2 topik tanpa konektor tetap komparasi.

        Insiden live 'data perbandingan servis 20000km penjualan 2024':
        regex lama menuntut konektor eksplisit -> False -> satu query monolitik.
        """
        assert cek_apakah_perlu_komparasi(
            "data perbandingan servis 20000km penjualan 2024") is True
        assert cek_apakah_perlu_komparasi(
            "perbandingan data servis 10000km berbanding penjualan 2025") is True
        assert cek_apakah_perlu_komparasi(
            "bandingkan omzet servis dan penjualan unit 2024") is True
        # Sinonim konektor yang sudah ada tidak boleh ikut rusak.
        assert cek_apakah_perlu_komparasi(
            "perbandingan service 20000km terhadap penjualan tahun 2024") is True
        assert cek_apakah_perlu_komparasi(
            "perbandingan penjualan vs servis tahun 2024") is True

    def test_komparasi_satu_entitas_tanpa_konektor_tetap_false(self):
        """Satu entitas (tahun apa pun) bukan komparasi antar divisi."""
        assert cek_apakah_perlu_komparasi("perbandingan penjualan 2024 dan 2025") is False
        assert cek_apakah_perlu_komparasi("perbandingan penjualan mobil") is False
        assert cek_apakah_perlu_komparasi("rasio servis") is False

    def test_segmen_entitas_berdampingan(self):
        """Segmentasi per kemunculan entitas: tiap topik dapat potongan teksnya."""
        from app.services.fanout_engine import _segmen_per_kemunculan_entitas
        seg = _segmen_per_kemunculan_entitas(
            "data perbandingan servis 20000km penjualan 2024")
        assert seg == [("servis 20000km", "servis"), ("penjualan 2024", "mobil")]
        # Satu entitas saja -> bukan ranah segmentasi berdampingan.
        assert _segmen_per_kemunculan_entitas("perbandingan penjualan 2024 vs 2025") == []


class TestLayer3DeterministicRatioEngineAndNarrative:
    """Verifikasi Layer 3: Deterministic Ratio Engine & Contextual Narrative Presenter."""

    def test_cross_domain_ratio_calculation_1_14x(self):
        """Verifikasi perhitungan rasio matematis 1.090 PKB vs 952 Unit -> 1,14x."""
        from app.services.fanout_engine import hitung_rasio_dua_domain
        d1 = {"title": "Jasa Servis Bengkel", "volume": 1090, "omzet": 0, "period": "2024"}
        d2 = {"title": "Unit Kendaraan", "volume": 952, "omzet": 189920000000, "period": "2024"}
        res = hitung_rasio_dua_domain(d1, d2, question="perbandingan service terhadap penjualan 2024")
        assert res["volume_ratio"] == 1.14
        assert res["volume_ratio_formatted"] == "1,14x"
        assert res["volume_pct"] == 114.5
        assert res["volume_pct_formatted"] == "114,5%"
        assert "1.090 PKB" in res["comparison_rows"][0]["detail"]
        assert "952 Unit" in res["comparison_rows"][0]["detail"]

    def test_safe_zero_handling_division(self):
        """Penanganan aman pembagian nol (ZeroDivisionError guards)."""
        from app.services.fanout_engine import hitung_rasio_dua_domain
        d1 = {"title": "Jasa Servis Bengkel", "volume": 1090, "omzet": 0, "period": "2024"}
        d_zero = {"title": "Unit Kendaraan", "volume": 0, "omzet": 0, "period": "2024"}

        # Pembagi nol tidak boleh melempar ZeroDivisionError
        res_zero = hitung_rasio_dua_domain(d1, d_zero, question="perbandingan service terhadap penjualan 2024")
        assert res_zero["volume_ratio"] is None
        assert res_zero["volume_ratio_formatted"] == "-"
        assert res_zero["revenue_ratio"] is None
        assert res_zero["revenue_ratio_formatted"] == "-"

        # Pembilang nol menghasilkan 0,00x
        res_zero2 = hitung_rasio_dua_domain(d_zero, d1, question="perbandingan service terhadap penjualan 2024")
        assert res_zero2["volume_ratio"] == 0.0
        assert res_zero2["volume_ratio_formatted"] == "0,00x"

    def test_susun_tab_komparasi_divisi_structured_metrics(self):
        """Tab komparasi menyertakan metrik rasio terstruktur saat tepat 2 domain dikomparasi."""
        from app.services.fanout_engine import susun_tab_komparasi_divisi
        domain_results = [
            {
                "id": "sub_servis",
                "title": "Jasa Servis Bengkel",
                "columns": ["tahun", "total_pkb_servis", "total_pendapatan_jasa"],
                "rows": [[2024, 1090, 0]],
                "raw_records": [{"tahun": 2024, "total_pkb_servis": 1090, "total_pendapatan_jasa": 0}],
                "row_count": 1
            },
            {
                "id": "sub_mobil",
                "title": "Unit Kendaraan",
                "columns": ["tahun", "total_unit_terjual", "total_omzet_unit"],
                "rows": [[2024, 952, 189920000000]],
                "raw_records": [{"tahun": 2024, "total_unit_terjual": 952, "total_omzet_unit": 189920000000}],
                "row_count": 1
            }
        ]
        komparasi = susun_tab_komparasi_divisi(domain_results, "perbandingan service 20000km terhadap penjualan tahun 2024")
        assert komparasi is not None
        assert len(komparasi["rows"]) == 2
        assert "metrics" in komparasi
        assert komparasi["metrics"]["volume_ratio"] == 1.14
        assert komparasi["metrics"]["volume_ratio_formatted"] == "1,14x"
        assert "comparison_rows" in komparasi
        assert len(komparasi["comparison_rows"]) == 2

    def test_ringkasan_eksekutif_multi_komparasi_dan_free_service_note(self):
        """Ringkasan eksekutif mensintesis kalimat narasi rasio dan catatan Free Service ATPM."""
        domain_results = [
            {
                "id": "sub_servis",
                "title": "Jasa Servis Bengkel",
                "columns": ["tahun", "total_pkb_servis", "total_pendapatan_jasa"],
                "rows": [[2024, 1090, 0]],
                "raw_records": [{"tahun": 2024, "total_pkb_servis": 1090, "total_pendapatan_jasa": 0}],
                "row_count": 1
            },
            {
                "id": "sub_mobil",
                "title": "Unit Kendaraan",
                "columns": ["tahun", "total_unit_terjual", "total_omzet_unit"],
                "rows": [[2024, 952, 189920000000]],
                "raw_records": [{"tahun": 2024, "total_unit_terjual": 952, "total_omzet_unit": 189920000000}],
                "row_count": 1
            }
        ]
        summary = susun_ringkasan_eksekutif_multi(
            domain_results,
            "perbandingan service 20000km terhadap penjualan tahun 2024"
        )
        # Rasio sintetis
        assert "Rasio Jasa Servis Bengkel terhadap Unit Kendaraan tercatat sebesar 1,14x (1.090 PKB berbanding 952 Unit)." in summary
        # Catatan Free Service ATPM
        assert "Free Service / Paket Hemat dengan subsidi ATPM" in summary


class TestLayer4RobustnessAndEdgeCases:
    """Verifikasi Kasus Uji Ekstrem, Penjagaan Double Counting, dan Klasifikasi Kolom Finansial Riil."""

    def test_column_classification_new_financial_columns(self):
        """Memastikan grand_total_servis, total_sparepart, total_bahan diklasifikasikan sebagai uang, dan total_wo sebagai qty."""
        from app.services.fanout_engine import _is_column_money, _is_column_qty
        # Finansial riil srvt_wodetail
        assert _is_column_money("grand_total_servis") is True
        assert _is_column_money("total_sparepart") is True
        assert _is_column_money("total_bahan") is True
        assert _is_column_money("grand_total") is True
        assert _is_column_money("total_servis") is True

        # Kuantitas operasional
        assert _is_column_qty("total_wo") is True
        assert _is_column_qty("jumlah_wo") is True
        assert _is_column_qty("total_spk") is True
        assert _is_column_qty("jumlah_pkb_wo") is True

        # Proteksi kolom nomor identitas/dokumen (bukan qty/uang)
        assert _is_column_qty("nomor_wo") is False
        assert _is_column_money("nomor_wo") is False
        assert _is_column_qty("nomor_spk") is False

    def test_anti_double_counting_multi_column_service(self):
        """Saat kueri servis menghasilkan grand_total_servis dan breakdown (jasa, part, bahan),
        omzet TIDAK boleh diduplikasi/dijumlahkan ganda."""
        from app.services.fanout_engine import susun_tab_komparasi_divisi, _ekstrak_volume_dan_omzet_domain
        domain_results = [
            {
                "id": "sub_servis",
                "title": "Jasa Servis Bengkel",
                "columns": ["tahun", "jumlah_pkb_wo", "total_pendapatan_jasa", "total_sparepart", "total_bahan", "grand_total_servis"],
                "rows": [[2024, 1090, 100_000_000, 30_000_000, 20_000_000, 150_000_000]],
                "raw_records": [{
                    "tahun": 2024,
                    "jumlah_pkb_wo": 1090,
                    "total_pendapatan_jasa": 100_000_000,
                    "total_sparepart": 30_000_000,
                    "total_bahan": 20_000_000,
                    "grand_total_servis": 150_000_000
                }],
                "row_count": 1
            },
            {
                "id": "sub_mobil",
                "title": "Unit Kendaraan",
                "columns": ["tahun", "total_unit_terjual", "total_omzet_unit"],
                "rows": [[2024, 952, 189_920_000_000]],
                "raw_records": [{"tahun": 2024, "total_unit_terjual": 952, "total_omzet_unit": 189_920_000_000}],
                "row_count": 1
            }
        ]
        # 1. Ekstraksi langsung harus mengambil grand_total_servis (150 juta), bukan komponen individual
        vol, omz, label = _ekstrak_volume_dan_omzet_domain(domain_results[0])
        assert vol == 1090
        assert omz == 150_000_000
        assert label == "PKB"

        # 2. Tab komparasi tidak boleh menduplikasi omzet menjadi 300 juta
        komparasi = susun_tab_komparasi_divisi(domain_results, "perbandingan servis terhadap penjualan 2024")
        assert komparasi is not None
        svc_row = next(r for r in komparasi["rows"] if r[0] == "Jasa Servis Bengkel")
        assert svc_row[1] == 1090
        assert svc_row[2] == 150_000_000  # Persis 150 Juta, bukan 300 Juta!

    def test_multi_year_alignment_tab_komparasi(self):
        """Ketika kueri mengembalikan data berbaris per tahun dan user menanyakan tahun 2024,
        tab komparasi harus memilih tahun 2024 bukan menjumlahkan semua tahun historis."""
        from app.services.fanout_engine import susun_tab_komparasi_divisi
        domain_results = [
            {
                "id": "sub_servis",
                "title": "Jasa Servis Bengkel",
                "columns": ["tahun", "total_pkb_servis", "grand_total_servis"],
                "rows": [
                    [2014, 39, 5_000_000],
                    [2020, 500, 50_000_000],
                    [2024, 1090, 150_000_000]
                ],
                "raw_records": [
                    {"tahun": 2014, "total_pkb_servis": 39, "grand_total_servis": 5_000_000},
                    {"tahun": 2020, "total_pkb_servis": 500, "grand_total_servis": 50_000_000},
                    {"tahun": 2024, "total_pkb_servis": 1090, "grand_total_servis": 150_000_000}
                ],
                "row_count": 3
            },
            {
                "id": "sub_mobil",
                "title": "Unit Kendaraan",
                "columns": ["tahun", "total_unit_terjual", "total_omzet_unit"],
                "rows": [[2024, 952, 189_920_000_000]],
                "raw_records": [{"tahun": 2024, "total_unit_terjual": 952, "total_omzet_unit": 189_920_000_000}],
                "row_count": 1
            }
        ]
        komparasi = susun_tab_komparasi_divisi(domain_results, "perbandingan servis terhadap penjualan tahun 2024")
        assert komparasi is not None
        svc_row = next(r for r in komparasi["rows"] if r[0] == "Jasa Servis Bengkel")
        assert svc_row[1] == 1090  # Mengambil tahun 2024 (1090), BUKAN sum 39+500+1090=1629
        assert svc_row[2] == 150_000_000

    def test_free_service_note_with_sparepart_sales(self):
        """Catatan subsidi Free Service ATPM harus tetap muncul jika jasa = 0,
        bahkan ketika pelanggan membeli sparepart (sehingga omzet servis total > 0)."""
        from app.services.fanout_engine import susun_ringkasan_eksekutif_multi
        domain_results = [
            {
                "id": "sub_servis",
                "title": "Jasa Servis Bengkel",
                "columns": ["tahun", "jumlah_pkb_wo", "total_pendapatan_jasa", "total_sparepart", "grand_total_servis"],
                "rows": [[2024, 1090, 0, 200_000_000, 200_000_000]],
                "raw_records": [{
                    "tahun": 2024,
                    "jumlah_pkb_wo": 1090,
                    "total_pendapatan_jasa": 0,
                    "total_sparepart": 200_000_000,
                    "grand_total_servis": 200_000_000
                }],
                "row_count": 1
            },
            {
                "id": "sub_mobil",
                "title": "Unit Kendaraan",
                "columns": ["tahun", "total_unit_terjual", "total_omzet_unit"],
                "rows": [[2024, 952, 189_920_000_000]],
                "raw_records": [{"tahun": 2024, "total_unit_terjual": 952, "total_omzet_unit": 189_920_000_000}],
                "row_count": 1
            }
        ]
        summary = susun_ringkasan_eksekutif_multi(domain_results, "perbandingan servis terhadap penjualan tahun 2024")
        assert "Rasio Jasa Servis Bengkel terhadap Unit Kendaraan tercatat sebesar 1,14x" in summary
        assert "Catatan: Volume servis mencakup program Free Service / Paket Hemat dengan subsidi ATPM." in summary

    def test_word_boundary_domain_order_prevents_false_substring_match(self):
        """Kata 'showroom' atau 'two' tidak boleh memicu term 'wo' untuk domain servis."""
        from app.services.fanout_engine import _tentukan_urutan_domain_dalam_pertanyaan
        d_svc = {"title": "Jasa Servis Bengkel", "id": "sub_servis"}
        d_unit = {"title": "Unit Kendaraan", "id": "sub_mobil"}
        # 'showroom' memuat substring 'wo' (sh-ow-room tidak, tapi misal 'network' atau kata dengan 'wo')
        # Di sini 'penjualan mobil' disebut pertama, kata dengan 'wo' di akhir
        item_1, item_2 = _tentukan_urutan_domain_dalam_pertanyaan(d_svc, d_unit, "penjualan unit mobil dua pintu di wonosobo")
        assert item_1["title"] == "Unit Kendaraan"
        assert item_2["title"] == "Jasa Servis Bengkel"


class TestLayer1TimeSeriesPresenterAlignment:
    """Verifikasi Layer 1: Time-Series Breakdown Detection & Presenter Aggregation."""

    def test_detection_time_series_breakdown(self):
        """Deteksi time series aktif bila terdapat kolom periode/bulan dan baris > 1."""
        from app.services.fanout_engine import _is_time_series_breakdown
        # Kolom bulanan -> time-series
        cols_ts = ["tahun", "bulan", "jumlah_pkb_wo", "grand_total_servis"]
        rows_ts = [{"tahun": 2024, "bulan": i, "jumlah_pkb_wo": 90, "grand_total_servis": 70_000_000} for i in range(1, 13)]
        assert _is_time_series_breakdown(cols_ts, rows_ts) is True

        # Kolom kuartal/minggu/periode
        assert _is_time_series_breakdown(["periode", "volume", "omzet"], [{"periode": "Q1"}, {"periode": "Q2"}]) is True
        assert _is_time_series_breakdown(["minggu", "volume", "omzet"], [{"minggu": 1}, {"minggu": 2}]) is True

        # Multi-year tahunan (bukan time-series breakdown bulanan/mingguan)
        cols_yearly = ["tahun", "total_pkb_servis"]
        rows_yearly = [{"tahun": 2020, "total_pkb_servis": 500}, {"tahun": 2024, "total_pkb_servis": 1090}]
        assert _is_time_series_breakdown(cols_yearly, rows_yearly) is False

        # Single row -> bukan breakdown
        assert _is_time_series_breakdown(cols_ts, [rows_ts[0]]) is False

    def test_agregasi_baris_time_series_servis_dan_penjualan(self):
        """Memastikan agregasi menjumlahkan seluruh 12 bulan dan menyaring target tahun 2024."""
        from app.services.fanout_engine import _agregasi_baris_time_series
        # 12 baris servis 2024
        rows_svc = [
            {"tahun": 2024, "bulan": i, "jumlah_pkb_wo": 90 if i < 12 else 100, "grand_total_servis": 70_000_000 if i < 12 else 103_950_000}
            for i in range(1, 13)
        ]
        # Total volume: 11 * 90 + 100 = 1090 PKB
        # Total omzet: 11 * 70_000_000 + 103_950_000 = 873_950_000 (Rp 873,95 Juta)
        cols_svc = ["tahun", "bulan", "jumlah_pkb_wo", "grand_total_servis"]
        agg_svc = _agregasi_baris_time_series(rows_svc, cols_svc, "perbandingan service 20000km terhadap penjualan tahun 2024")
        assert agg_svc["jumlah_pkb_wo"] == 1090
        assert agg_svc["grand_total_servis"] == 873_950_000

        # 12 baris penjualan mobil 2024
        rows_unit = [
            {"tahun": 2024, "bulan": i, "jumlah_unit": 79 if i < 12 else 83, "omzet": 15_500_000_000 if i < 12 else 19_420_000_000}
            for i in range(1, 13)
        ]
        # Total volume: 11 * 79 + 83 = 952 unit
        # Total omzet: 11 * 15.5M + 19.42M = 189_920_000_000 (Rp 189,92 Miliar)
        cols_unit = ["tahun", "bulan", "jumlah_unit", "omzet"]
        agg_unit = _agregasi_baris_time_series(rows_unit, cols_unit, "perbandingan service 20000km terhadap penjualan tahun 2024")
        assert agg_unit["jumlah_unit"] == 952
        assert agg_unit["omzet"] == 189_920_000_000

    def test_susun_ringkasan_eksekutif_multi_time_series_alignment(self):
        """Memastikan narasi ringkasan eksekutif merangkum 1.090 PKB servis, Rp 873,95 Juta, 952 unit mobil, Rp 189,92 Miliar, rasio 1,14x."""
        from app.services.fanout_engine import susun_ringkasan_eksekutif_multi
        rows_svc = [
            {"tahun": 2024, "bulan": i, "jumlah_pkb_wo": 90 if i < 12 else 100, "grand_total_servis": 70_000_000 if i < 12 else 103_950_000, "total_pendapatan_jasa": 0}
            for i in range(1, 13)
        ]
        rows_unit = [
            {"tahun": 2024, "bulan": i, "jumlah_unit": 79 if i < 12 else 83, "omzet": 15_500_000_000 if i < 12 else 19_420_000_000}
            for i in range(1, 13)
        ]
        domain_results = [
            {
                "id": "sub_servis",
                "title": "Jasa Servis Bengkel",
                "columns": ["tahun", "bulan", "jumlah_pkb_wo", "grand_total_servis", "total_pendapatan_jasa"],
                "raw_records": rows_svc,
                "rows": [[r["tahun"], r["bulan"], r["jumlah_pkb_wo"], r["grand_total_servis"], r["total_pendapatan_jasa"]] for r in rows_svc],
                "row_count": len(rows_svc)
            },
            {
                "id": "sub_mobil",
                "title": "Unit Kendaraan",
                "columns": ["tahun", "bulan", "jumlah_unit", "omzet"],
                "raw_records": rows_unit,
                "rows": [[r["tahun"], r["bulan"], r["jumlah_unit"], r["omzet"]] for r in rows_unit],
                "row_count": len(rows_unit)
            }
        ]
        question = "Apakah data perbandingan service 20000km terhadap penjualan mobil tahun 2024 sudah benar?"
        summary = susun_ringkasan_eksekutif_multi(domain_results, question)

        # Cek angka volume & nominal teragregasi penuh
        assert "1.090 PKB servis" in summary
        assert "Rp 873,95 Juta" in summary
        assert "952 unit mobil" in summary
        assert "Rp 189,92 Miliar" in summary
        # Cek rasio volume 1.090 / 952 = 1,14x
        assert "1,14x" in summary
        # Tidak boleh menyebut 12 baris sebagai "12 transaksi"
        assert "12 transaksi" not in summary
        # Tidak boleh hanya mengambil baris bulan 12 (100 PKB / 83 unit)
        assert "100 PKB" not in summary
        assert "83 unit" not in summary


class TestLayer2VerificationIntentFilter:
    """Verifikasi Layer 2: Deteksi Pertanyaan Verifikasi & Penolakan Fan-Out."""

    def test_is_verification_question_patterns(self):
        """Mendeteksi berbagai variasi pertanyaan verifikasi data."""
        from app.services.fanout_engine import _is_verification_question
        assert _is_verification_question("Apakah data perbandingan service 20000km terhadap penjualan tahun 2024 sudah benar?") is True
        assert _is_verification_question("loh saya tanya bener ini datanya?") is True
        assert _is_verification_question("apakah datanya sudah benar?") is True
        assert _is_verification_question("bener ini datanya?") is True
        assert _is_verification_question("apakah data ini valid?") is True
        assert _is_verification_question("bener ga angkanya?") is True

        # Pertanyaan operasional biasa tidak boleh dianggap verifikasi
        assert _is_verification_question("tampilkan 5 mobil terlaris dan 5 pelanggan teratas") is False
        assert _is_verification_question("berapa total penjualan tahun 2025?") is False
        assert _is_verification_question("bandingkan servis vs penjualan tahun 2024") is False

        # Variasi bahasa percakapan Indonesia (beneran, yakin, inversi)
        assert _is_verification_question("beneran datanya?") is True
        assert _is_verification_question("beneran nih datanya?") is True
        assert _is_verification_question("kamu yakin ini bener?") is True
        assert _is_verification_question("yakin ini benar?") is True
        assert _is_verification_question("ini bener datanya?") is True

    def test_fanout_and_multiquery_rejected_on_verification(self):
        """Pertanyaan verifikasi tidak boleh memicu dekomposisi multi-tab atau fan-out SQL."""
        from app.services.fanout_engine import cek_apakah_minta_multi_query, cek_apakah_perlu_fanout, cek_apakah_minta_rincian_terpisah
        q_verif = "Apakah data perbandingan service 20000km terhadap penjualan tahun 2024 sudah benar?"
        assert cek_apakah_minta_multi_query(q_verif) is None
        assert cek_apakah_perlu_fanout(q_verif) is None
        assert cek_apakah_minta_rincian_terpisah(q_verif) is None

    def test_agregasi_baris_time_series_uppercase_and_mixed_keys(self):
        """Memastikan agregasi time-series tahan terhadap kolom/kunci huruf kapital/TitleCase."""
        from app.services.fanout_engine import _agregasi_baris_time_series
        rows_uppercase = [
            {"Bulan": i, "Jumlah_PKB_WO": 100, "Grand_Total_Servis": 50_000_000.0}
            for i in range(1, 13)
        ]
        cols = ["Bulan", "Jumlah_PKB_WO", "Grand_Total_Servis"]
        agg = _agregasi_baris_time_series(rows_uppercase, cols, "perbandingan service 2024")
        assert agg["jumlah_pkb_wo"] == 1200
        assert agg["grand_total_servis"] == 600_000_000.0

    def test_susun_tab_komparasi_divisi_uppercase_and_list_tuples(self):
        """Memastikan tab komparasi menangani dictionary uppercase dan baris list/tuple dengan jasa."""
        from app.services.fanout_engine import susun_tab_komparasi_divisi
        domain_results = [
            {
                "id": "servis",
                "title": "Servis Bengkel",
                "columns": ["bulan", "jumlah_pkb_wo", "total_pendapatan_jasa", "grand_total_servis"],
                "rows": [[i, 100, 1_000_000.0, 50_000_000.0] for i in range(1, 13)],
                "row_count": 12,
            },
            {
                "id": "penjualan",
                "title": "Penjualan Unit",
                "columns": ["Bulan", "Jumlah_Unit", "Omzet"],
                "rows": [{"Bulan": i, "Jumlah_Unit": 80, "Omzet": 15_000_000_000.0} for i in range(1, 13)],
                "row_count": 12,
            }
        ]
        res = susun_tab_komparasi_divisi(domain_results, "komparasi servis vs unit 2024")
        assert res is not None
        assert res["rows"][0][1] == 1200
        assert res["rows"][0][2] == 600_000_000.0
        assert res["rows"][1][1] == 960
        assert res["rows"][1][2] == 180_000_000_000.0
        assert res["metrics"]["jasa_1"] == 12_000_000.0

    def test_universal_sanitasi_kueri_kilometer_all_intervals(self):
        """Memastikan sanitasi kilometer bekerja universal untuk 10K, 20K, 30K, 40K, 50K dan lolos AST verifier."""
        from app.services.fanout_engine import sanitasi_kueri_kilometer
        from app.services.sql_guard import verify_sql

        schema = {
            "tables": {
                "srvt_wodetail": {
                    "columns": [{"name": "nomor_wo"}, {"name": "nama_tasklist"}]
                }
            }
        }
        test_cases = [
            ("10", ["110", "210", "100"]),
            ("20", ["120", "220"]),
            ("30", ["130", "230"]),
            ("40", ["140", "240"]),
            ("50", ["150", "250"]),
        ]
        for km, negs in test_cases:
            raw_sql = f"SELECT nomor_wo FROM srvt_wodetail d WHERE (d.nama_tasklist ILIKE '%{km}.000%' OR d.nama_tasklist ILIKE '%{km}K%')"
            clean_sql = sanitasi_kueri_kilometer(raw_sql)
            for neg in negs:
                assert f"NOT ILIKE '%{neg}%'" in clean_sql, f"KM {km} should negate {neg}"
            # Pastikan lolos verifier AST Gate #1-#4
            v_res = verify_sql(clean_sql, schema_config=schema)
            assert v_res["ok"] is True, f"Verifier failed for KM {km}: {v_res.get('reason')}"

    def test_universal_sanitasi_kueri_kilometer_single_pattern(self):
        """Memastikan pola tunggal ILIKE '%20K%' tanpa OR juga terlindungi."""
        from app.services.fanout_engine import sanitasi_kueri_kilometer
        raw_sql = "SELECT nomor_wo FROM srvt_wodetail d WHERE d.nama_tasklist ILIKE '%20K%'"
        clean_sql = sanitasi_kueri_kilometer(raw_sql)
        assert "NOT ILIKE '%120%'" in clean_sql
        assert "NOT ILIKE '%220%'" in clean_sql
        assert "% 20K%" in clean_sql


# ---------------------------------------------------------------------------
# Omzet servis tab fanout = grandtotal faktur + tanggal faktur.
#
# Insiden: tab "Jasa Servis Bengkel" didefinisikan `SUM(d.jasa + d.part + d.bahan)`
# dari srvt_wodetail — definisi berbeda dari KB/thesaurus (dan dari fix 46e4fc9)
# sehingga angkanya bisa berbeda dari Rp 14.650.498.858 (baseline 2025).
# Rincian per tasklist tetap boleh sebagai agregat terpisah.
# ---------------------------------------------------------------------------

OMZET_SERVIS_2025_FAKTUR = 14_650_498_858
OMZET_SERVIS_2025_WO = 14_646_639_247  # filter tanggal WO = angka salah


def test_hint_servis_omzet_dari_grandtotal_faktur():
    """HINT domain 'service' (3S) wajib: omzet = SUM(f.grandtotal) dari srvt_faktur."""
    from app.services.fanout_engine import ENTITY_TAXONOMY

    hint = ENTITY_TAXONOMY["servis"]["hint"]
    assert "srvt_faktur" in hint
    assert "SUM(f.grandtotal)" in hint
    assert "SUM(d.jasa + d.part + d.bahan)" not in hint
    assert "grand_total_servis = COALESCE(SUM(d.jasa" not in hint


def test_hint_servis_periode_pakai_tanggal_faktur():
    """Filter periode omzet wajib 'f.tanggal', bukan tanggal buka WO."""
    from app.services.fanout_engine import ENTITY_TAXONOMY

    hint = ENTITY_TAXONOMY["servis"]["hint"]
    assert "f.tanggal" in hint
    assert "standar akuntansi" in hint.lower()
    assert "14.650.498.858" in hint
    # Join relasi faktur->WO harus eksplisit.
    assert "f.nomor_wo = w.nomor" in hint


def test_domain_servis_3s_omzet_dari_grandtotal_faktur():
    """Domain 'service' pada fanout 3S (performa transaksi) memakai definisi yang sama."""
    info = cek_apakah_perlu_fanout("bagaimana performa transaksi tahun 2025")
    assert info is not None
    service = next(d for d in info["domains"] if d["id"] == "service")
    hint = service["hint"]
    assert service["title"] == "Jasa Servis Bengkel"
    assert "COALESCE(SUM(f.grandtotal), 0) AS grand_total_servis" in hint
    assert "srvt_faktur" in hint
    assert "f.tanggal" in hint
    assert "SUM(d.jasa + d.part + d.bahan)" not in hint
    # Rincian per tasklist tetap disebut (definisi berbeda, bukan sumber omzet).
    assert "jasa/part/bahan" in hint
    # Nama kolom sah saja: cegah halusinasi d.nowo/d.nomorwo (insiden verifier).
    assert "d.nowo" not in hint
    assert "d.nomorwo" not in hint
    assert "f.nomor_wo = w.nomor" in hint


def test_multi_sql_prompt_memuat_aturan_omzet_servis_dan_larangan_cross_join():
    """Prompt multi-domain membawa aturan omzet servis + larangan CROSS JOIN."""
    info = cek_apakah_perlu_fanout("bagaimana performa transaksi tahun 2025")
    prompt = susun_multi_sql_prompt("bagaimana performa transaksi tahun 2025", info, "CTX")
    assert "CRITICAL SERVICE REVENUE" in prompt
    assert "SUM(f.grandtotal)" in prompt
    assert "f.tanggal" in prompt
    assert "14.650.498.858" in prompt
    # CROSS JOIN ditolak verifier -> prompt wajib melarang + menawarkan scalar subquery.
    assert "CROSS JOIN is ALWAYS rejected" in prompt
    assert "SCALAR SUBQUERIES" in prompt


def _sql_omzet_servis_2025(sumber_tanggal: str) -> str:
    """SQL omzet servis 2025 dengan kolom tanggal periode yang dapat ditukar.

    `sumber_tanggal` = 'f.tanggal' (kontrak baru: tanggal faktur) atau 'w.tanggal'
    (pembanding lama: tanggal buka WO). Kedua varian identik kecuali kolom tanggal
    filter, sehingga selisih yang terukur murni berasal dari pilihan kolom periode.
    """
    return (
        "SELECT COUNT(DISTINCT w.nomor) AS jumlah_pkb_wo, "
        "COALESCE(SUM(f.grandtotal), 0) AS grand_total_servis "
        "FROM srvt_faktur f JOIN srvt_wo w ON f.nomor_wo = w.nomor "
        "WHERE NOT COALESCE(f.batal, FALSE) AND NOT COALESCE(w.batal, FALSE) "
        f"AND {sumber_tanggal} >= '2025-01-01' AND {sumber_tanggal} < '2026-01-01'"
    )


@pytest.mark.integration
@pytest.mark.anyio
async def test_db_omzet_servis_2025_tab_fanout():
    """DB nyata: SQL tab servis (tanggal faktur) = Rp 14.650.498.858, bukan 14.646.639.247."""
    from tests.test_vanna_omzet_servis import _pool_tenant

    manager, pool, core, tenant = await _pool_tenant()
    try:
        async with pool.acquire() as conn:
            benar = await conn.fetchrow(_sql_omzet_servis_2025("f.tanggal"))
            salah = await conn.fetchrow(_sql_omzet_servis_2025("w.tanggal"))

        assert int(benar["grand_total_servis"]) == OMZET_SERVIS_2025_FAKTUR, dict(benar)
        assert int(benar["jumlah_pkb_wo"]) > 0
        assert int(salah["grand_total_servis"]) == OMZET_SERVIS_2025_WO, dict(salah)
        assert int(benar["grand_total_servis"]) != OMZET_SERVIS_2025_WO
    finally:
        await manager.close_all()
        await core.close()


