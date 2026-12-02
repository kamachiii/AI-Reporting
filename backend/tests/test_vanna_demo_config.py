import pytest

from app.services.agen.jawaban_agen import (
    bersihkan_hasil_query_kedaluwarsa,
    bersihkan_hasil_query_vanna,
    csv_aman, finalisasi_status_dan_jawaban, temperatur_demo, validasi_host_loopback,
    validasi_target_clone_db, validasi_target_db, jawaban_agregat_scalar,
    jawaban_agregat_satu_baris,
    jawaban_fanout_terverifikasi,
    jawaban_rincian_bulanan,
    pilih_ringkasan_final, adalah_teks_hasil_tool,
    kode_error_provider_akses,
    kode_error_provider_transien,
)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "127.2.3.4", "::1"])
def test_vanna_demo_mengizinkan_loopback(host):
    assert validasi_host_loopback(host) == host.lower()


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "demo.local", ""])
def test_vanna_demo_menolak_bind_non_loopback(host):
    with pytest.raises(ValueError, match="hanya boleh bind"):
        validasi_host_loopback(host)


@pytest.mark.parametrize("value", ["=1+1", " =1+1", "\t@SUM(A1:A2)", "\ufeff-1+2"])
def test_csv_mengamankan_formula_setelah_whitespace(value):
    assert csv_aman(value) == "'" + value


@pytest.mark.parametrize("value", ["\u00a0=1+1", "\v+cmd", "\ufeff =1+1"])
def test_csv_mengamankan_formula_setelah_unicode_dan_control_whitespace(value):
    assert csv_aman(value) == "'" + value


def test_csv_mempertahankan_nilai_nonformula_dan_nonnumeric():
    assert csv_aman(" -1") == "' -1"
    assert csv_aman(-1) == -1
    assert csv_aman(" teks") == " teks"


@pytest.mark.parametrize(
    ("database", "host", "port"),
    [("poc_vanna_tenant", "localhost", 5432),
     ("backup_demo_otobitzcloud", "localhost", 5432),
     ("poc_vanna_tenant", "db.remote", 5432),
     ("poc_vanna_tenant", "127.0.0.1", 5433),
     ("poc_vanna_tenant", "localhost", True)],
)
def test_guard_database_poc(database, host, port):
    if database == "poc_vanna_tenant" and host == "localhost" and port == 5432:
        validasi_target_clone_db(database, host, port)
    else:
        with pytest.raises(ValueError):
            validasi_target_clone_db(database, host, port)


def test_guard_master_tst01_hanya_mengizinkan_backup_lokal_eksplisit():
    validasi_target_db("backup_demo_otobitzcloud", "localhost", 5432,
                       "master_tst01_readonly")
    with pytest.raises(ValueError):
        validasi_target_db("demo_otobitzcloud", "localhost", 5432,
                           "master_tst01_readonly")
    with pytest.raises(ValueError):
        validasi_target_db("backup_demo_otobitzcloud", "103.179.57.59", 5432,
                           "master_tst01_readonly")
    with pytest.raises(ValueError):
        validasi_target_db("backup_demo_otobitzcloud", "localhost", 5433,
                           "master_tst01_readonly")


def test_agregat_scalar_divalidasi_diringkas_tanpa_llm():
    eksekusi = [{
        "sql": "SELECT COUNT(nomor) AS unit_terjual FROM untt_penjualan LIMIT 500",
        "kolom": ["unit_terjual"],
        "n_baris": 1,
        "nilai_agregat_teks": "350",
        "meta": False,
    }]
    verifier = [{"ok": True, "meta": False}]

    assert jawaban_agregat_scalar(eksekusi, verifier, True) == (
        "Hasil agregat: unit terjual = 350."
    )
    assert jawaban_agregat_scalar(eksekusi, verifier, False) is None


@pytest.mark.parametrize(
    ("sql", "kolom", "baris", "nilai"),
    [
        ("SELECT COUNT(*) AS total FROM t GROUP BY status", ["total"], 1, "1"),
        ("SELECT COUNT(*) AS total, SUM(x) AS jumlah FROM t", ["total", "jumlah"], 1, "1"),
        ("SELECT status, COUNT(*) AS total FROM t", ["total"], 1, "1"),
        ("SELECT amount AS total FROM t", ["total"], 1, "1"),
        ("SELECT COUNT(*) AS total FROM t", ["total"], 2, "1"),
        ("SELECT COUNT(*) AS total FROM t", ["total"], 1, "NaN"),
    ],
)
def test_agregat_kompleks_atau_tidak_aman_tetap_ke_llm(sql, kolom, baris, nilai):
    eksekusi = [{
        "sql": sql,
        "kolom": kolom,
        "n_baris": baris,
        "nilai_agregat_teks": nilai,
        "meta": False,
    }]
    assert jawaban_agregat_scalar(eksekusi, [{"ok": True}], True) is None


def test_agregat_scalar_format_nominal_id_dan_tolak_verifier():
    eksekusi = [{
        "sql": "SELECT SUM(total) AS total_omzet FROM faktur",
        "kolom": ["total_omzet"],
        "n_baris": 1,
        "nilai_agregat_teks": "1234567.50",
        "meta": False,
    }]
    assert jawaban_agregat_scalar(eksekusi, [{"ok": True}], True) == (
        "Hasil agregat: total omzet = 1.234.567,5."
    )
    assert jawaban_agregat_scalar(eksekusi, [{"ok": False}], True) is None


def test_agregat_multi_kolom_satu_baris_tidak_perlu_finalisasi_llm():
    eksekusi = [{
        "sql": "SELECT COUNT(DISTINCT w.nomor) AS jumlah_pkb, "
               "SUM(d.jasa) AS total_jasa FROM srvt_wo w "
               "JOIN srvt_wodetail d ON d.nomor_wo = w.nomor LIMIT 500",
        "kolom": ["jumlah_pkb", "total_jasa"],
        "n_baris": 1,
        "cuplikan": [{"jumlah_pkb": 12398, "total_jasa": 2572447584.0}],
        "meta": False,
    }]
    assert jawaban_agregat_satu_baris(eksekusi, [{"ok": True}], True) == (
        "Hasil agregat: jumlah pkb = 12.398; total jasa = 2.572.447.584."
    )
    assert jawaban_agregat_satu_baris(eksekusi, [{"ok": True}], False) is None
    assert jawaban_agregat_satu_baris(eksekusi, [{"ok": False}], True) is None


def test_ringkasan_bulanan_terverifikasi_memakai_puncak_yang_ada_di_hasil():
    sql = (
        "SELECT DATE_TRUNC('month', tanggal)::date AS bulan, "
        "COUNT(*) AS total_transaksi, SUM(jhakhir) AS omzet_total "
        "FROM untt_penjualan WHERE EXTRACT(YEAR FROM tanggal) = 2025 "
        "GROUP BY DATE_TRUNC('month', tanggal) ORDER BY bulan LIMIT 500"
    )
    rows = [
        {"bulan": f"2025-{month:02d}-01", "total_transaksi": month * 10,
         "omzet_total": month * 1_000_000}
        for month in range(1, 4)
    ]
    eksekusi = [{
        "sql": sql, "kolom": ["bulan", "total_transaksi", "omzet_total"],
        "n_baris": len(rows), "baris": rows, "meta": False,
    }]
    verifier = [{"ok": True, "sql_final_verifier": sql}]

    answer = jawaban_rincian_bulanan(
        eksekusi, verifier, True, "tampilkan penjualan 2025"
    )

    assert answer == (
        "Rincian tersedia untuk 3 bulan. omzet tertinggi: Rp 3.000.000 "
        "pada Maret 2025. transaksi tertinggi: 30 pada Maret 2025."
    )


def test_ringkasan_bulanan_memilih_omzet_gabungan_batal_dari_metrik_status():
    sql = (
        "SELECT DATE_TRUNC('month', tanggal)::date AS bulan, "
        "SUM(jhakhir) AS total_omzet_incl_batal, "
        "SUM(jhakhir) FILTER (WHERE batal = false) AS total_omzet_valid, "
        "SUM(jhakhir) FILTER (WHERE batal = true) AS total_omzet_batal "
        "FROM untt_penjualan WHERE EXTRACT(YEAR FROM tanggal) = 2025 "
        "GROUP BY DATE_TRUNC('month', tanggal) ORDER BY bulan LIMIT 500"
    )
    rows = [
        {"bulan": "2025-01-01", "total_omzet_incl_batal": 1_000_000,
         "total_omzet_valid": 900_000, "total_omzet_batal": 100_000},
        {"bulan": "2025-02-01", "total_omzet_incl_batal": 2_500_000,
         "total_omzet_valid": 1_500_000, "total_omzet_batal": 1_000_000},
    ]
    answer = jawaban_rincian_bulanan([{
        "sql": sql,
        "kolom": ["bulan", "total_omzet_incl_batal", "total_omzet_valid",
                  "total_omzet_batal"],
        "n_baris": len(rows), "baris": rows, "meta": False,
    }], [{"ok": True, "sql_final_verifier": sql}], True,
       "tampilkan penjualan 2025 termasuk yang batal")

    assert answer == (
        "Rincian tersedia untuk 2 bulan. omzet termasuk transaksi batal "
        "tertinggi: Rp 2.500.000 pada Februari 2025."
    )


@pytest.mark.parametrize("changes", [
    {"ada_hasil_tool": False},
    {"verifier": [{"ok": False}]},
    {"pertanyaan": "berapa total penjualan tahun 2025"},
    {"sql_final_verifier": "SELECT 1"},
    {"duplicate_month": True},
    {"n_baris": 500},
])
def test_ringkasan_bulanan_menolak_hasil_tidak_terverifikasi_atau_tidak_sesuai(changes):
    sql = (
        "SELECT DATE_TRUNC('month', tanggal)::date AS bulan, "
        "COUNT(*) AS total_transaksi, SUM(jhakhir) AS omzet_total "
        "FROM untt_penjualan WHERE EXTRACT(YEAR FROM tanggal) = 2025 "
        "GROUP BY DATE_TRUNC('month', tanggal) ORDER BY bulan LIMIT 500"
    )
    rows = [
        {"bulan": "2025-01-01", "total_transaksi": 5, "omzet_total": 100},
        {"bulan": "2025-02-01", "total_transaksi": 8, "omzet_total": 200},
    ]
    if changes.get("duplicate_month"):
        rows[1]["bulan"] = "2025-01-15"
    eksekusi = [{
        "sql": sql, "kolom": ["bulan", "total_transaksi", "omzet_total"],
        "n_baris": changes.get("n_baris", len(rows)), "baris": rows, "meta": False,
    }]
    verifier = changes.get("verifier", [{
        "ok": True,
        "sql_final_verifier": changes.get("sql_final_verifier", sql),
    }])

    assert jawaban_rincian_bulanan(
        eksekusi, verifier, changes.get("ada_hasil_tool", True),
        changes.get("pertanyaan", "tampilkan penjualan 2025"),
    ) is None


@pytest.mark.parametrize("sql,rows,preview", [
    ("SELECT status, COUNT(*) FROM t GROUP BY status", 1,
     [{"status": 1, "total": 2}]),
    ("SELECT id, SUM(jasa) FROM t", 1,
     [{"id": 1, "total": 2}]),
    ("SELECT COUNT(*), SUM(jasa) FROM t", 2,
     [{"id": 1, "total": 2}]),
    ("SELECT COUNT(*), SUM(jasa) FROM t", 1,
     [{"id": 1, "total": float("nan")}]),
])
def test_agregat_multi_kolom_yang_tidak_aman_tetap_ke_llm(sql, rows, preview):
    eksekusi = [{"sql": sql, "kolom": ["id", "total"], "n_baris": rows,
                 "cuplikan": preview, "meta": False}]
    assert jawaban_agregat_satu_baris(eksekusi, [{"ok": True}], True) is None


def test_ringkasan_scalar_deterministik_menghapus_teks_tool_mentah():
    mentah = "unit_terjual\n350\nResults saved to file: query_results_secret.csv"
    assert pilih_ringkasan_final("OK", [], mentah, "Hasil agregat: unit terjual = 350.") == (
        "Hasil agregat: unit terjual = 350."
    )
    assert pilih_ringkasan_final("PARTIAL", [{"gate": "budget"}], mentah, "jawaban") == mentah


def test_output_run_sql_tool_dikeluarkan_dari_ringkasan_user():
    mentah = (
        "unit,omzet,diskon\\r\\n350,69825000000,11129230987\\n"
        "Results saved to file: query_results_975e5a09.csv\\n"
        "**IMPORTANT: FOR VISUALIZE_DATA USE FILENAME: query_results_975e5a09.csv**"
    )
    assert adalah_teks_hasil_tool(mentah)
    assert not adalah_teks_hasil_tool("Total penjualan tahun 2025 sebesar Rp 69,8 miliar.")


@pytest.mark.parametrize("status_code", [408, 409, 425, 429, 500, 502, 503, 504, 599])
def test_provider_status_transien_diklasifikasi_terpisah_dari_verifier(status_code):
    error = RuntimeError("provider temporary failure")
    error.status_code = status_code
    assert kode_error_provider_transien(error) == status_code


@pytest.mark.parametrize("status_code", [400, 401, 403, 404])
def test_provider_error_nontransien_tidak_diberi_pesan_coba_lagi(status_code):
    error = RuntimeError("request rejected")
    error.status_code = status_code
    assert kode_error_provider_transien(error) is None


@pytest.mark.parametrize("status_code", [401, 403])
def test_penolakan_akses_provider_diklasifikasi_terpisah_dari_verifier(status_code):
    error = RuntimeError("provider access denied")
    error.status_code = status_code
    assert kode_error_provider_akses(error) == status_code


def test_file_csv_hasil_run_sql_dihapus_tanpa_menghapus_file_lain(tmp_path):
    user_dir = tmp_path / "1234567890abcdef"
    user_dir.mkdir()
    hasil = user_dir / "query_results_ab12cd34.csv"
    lain = user_dir / "hasil_golden.json"
    hasil.write_text("row data", encoding="utf-8")
    lain.write_text("tetap ada", encoding="utf-8")

    # Explicit cutoff avoids filesystem timestamp granularity / clock-skew flakes.
    assert bersihkan_hasil_query_vanna(
        user_dir, sekarang=hasil.stat().st_mtime + 1
    ) == 1
    assert not hasil.exists()
    assert lain.exists()
    assert user_dir.exists()


def test_cleanup_startup_hanya_hapus_csv_query_yang_lebih_tua_dari_24_jam(tmp_path):
    hash_dir = tmp_path / "1234567890abcdef"
    hash_dir.mkdir()
    stale = hash_dir / "query_results_stale.csv"
    fresh = hash_dir / "query_results_fresh.csv"
    unrelated = hash_dir / "keep.csv"
    invalid_dir = tmp_path / "not-a-user-hash"
    invalid_dir.mkdir()
    ignored = invalid_dir / "query_results_old.csv"
    for path in (stale, fresh, unrelated, ignored):
        path.write_text("x", encoding="utf-8")
    stale.touch()
    import os
    os.utime(stale, (100, 100))

    assert bersihkan_hasil_query_kedaluwarsa(tmp_path, sekarang=86400 + 101) == 1
    assert not stale.exists()
    assert fresh.exists() and unrelated.exists() and ignored.exists()


def test_verifier_rejection_marks_partial_and_hides_model_claims():
    status, capped, answer = finalisasi_status_dan_jawaban(
        "OK", ["Jumlah servis 13.097 dan omzet Rp13,59 M"],
        [{"gate": "budget"}], [{"sql": "SELECT 1"}], 6,
    )
    assert status == "PARTIAL" and not capped
    assert "13.097" not in answer and "Rp13,59 M" not in answer


def test_rejected_draft_does_not_fail_verified_final_query():
    status, capped, answer = finalisasi_status_dan_jawaban(
        "OK", ["Jawaban akhir"],
        [{"gate": "whitelist"}],
        [{"sql": "SELECT mekanik, COUNT(*) FROM servis GROUP BY mekanik"}],
        6,
        final_query_verified=True,
    )
    assert status == "OK" and not capped
    assert "lolos verifier" in answer
    assert "Jawaban akhir" not in answer


def test_final_summary_from_matching_executed_result_survives_earlier_repair():
    status,capped,answer=finalisasi_status_dan_jawaban(
        'OK',['Dugaan awal 999 transaksi'],[{'gate':'bentuk'}],
        [{'sql':'SELECT model,COUNT(*) FROM sales GROUP BY model'}],6,
        final_query_verified=True,final_result_summary='Model A tercatat 10 unit.')
    assert status=='OK' and not capped
    assert answer=='Model A tercatat 10 unit.'


@pytest.mark.parametrize('failure',['TIMEOUT >300s','ERROR: provider failed',
    'PROVIDER_UNAVAILABLE: HTTP 503','PROVIDER_ACCESS_DENIED: HTTP 401'])
def test_final_summary_does_not_hide_provider_or_runtime_failure(failure):
    status,_,answer=finalisasi_status_dan_jawaban(
        failure,['Permintaan gagal'],[{'gate':'bentuk'}],[{'sql':'SELECT 1'}],6,
        final_query_verified=True,final_result_summary='Model A tercatat 10 unit.')
    assert status==failure and 'Model A' not in answer


def test_fanout_result_only_skips_final_llm_after_matching_verified_execution():
    sql = "SELECT bulan, SUM(omzet) AS omzet FROM laporan GROUP BY bulan"
    answer = jawaban_fanout_terverifikasi(
        [{"sql": sql, "n_baris": 12, "meta": False}],
        [{"sql": sql, "sql_final_verifier": sql, "ok": True, "meta": False}],
        True,
    )
    assert answer == "Query sudah lolos verifikasi. Rincian hasil tersedia pada tabel."


@pytest.mark.parametrize(("execution", "verdicts", "has_tool_result"), [
    ([{"sql": "SELECT 1", "n_baris": 1}], [{"sql_final_verifier": "SELECT 1", "ok": False}], True),
    ([{"sql": "SELECT 1", "n_baris": 1}], [{"sql_final_verifier": "SELECT 1", "ok": True}], False),
    ([{"sql": "SELECT 1", "n_baris": 1}], [{"sql_final_verifier": "SELECT 2", "ok": True}], True),
    ([{"sql": "SELECT 1", "n_baris": 1, "meta": True}], [{"sql_final_verifier": "SELECT 1", "ok": True}], True),
    ([{"sql": "SELECT 1", "n_baris": 1}], [
        {"sql_final_verifier": "SELECT 1", "ok": True},
        {"sql_final_verifier": "SELECT 2", "ok": False},
    ], True),
])
def test_fanout_result_only_keeps_llm_path_without_verified_final_data(
    execution, verdicts, has_tool_result,
):
    assert jawaban_fanout_terverifikasi(
        execution, verdicts, has_tool_result,
    ) is None


def test_verified_final_query_can_succeed_even_when_agent_reaches_tool_cap():
    status, capped, answer = finalisasi_status_dan_jawaban(
        "OK", ["Tool limit reached after 6 executions"],
        [{"gate": "whitelist"}],
        [{"sql": "SELECT mekanik, COUNT(*) FROM servis GROUP BY mekanik"} for _ in range(5)],
        6,
        final_query_verified=True,
    )
    assert status == "OK" and capped
    assert "lolos verifier" in answer


def test_tool_limit_is_not_reported_as_success():
    status, capped, answer = finalisasi_status_dan_jawaban(
        "OK", ["Tool limit reached after 6 executions"], [], [{"sql": "SELECT 1"}], 6,
    )
    assert status == "PARTIAL" and capped
    assert "Tool limit reached" not in answer


def test_all_rejected_has_no_data_answer():
    status, _, answer = finalisasi_status_dan_jawaban(
        "OK", ["Jumlah servis 999"], [{"gate": "budget"}], [], 6,
    )
    assert status == "DITOLAK" and "999" not in answer


def test_kb_servis_mengikat_scope_tabel_per_aturan_dan_filter_km():
    from app.services.agen.kb_context import KB_SEMUA

    unit_entry = next(item for item in KB_SEMUA if item.get("id") == "AD-servis_bengkel-05")
    filter_km = next(item for item in KB_SEMUA if item.get("id") == "AD-servis_bengkel-06")
    assert "COUNT(DISTINCT srvt_wo.nomor)" in unit_entry["isi"]
    assert "srvt_wo" in unit_entry["tabel"]
    assert "glbm_customer" not in unit_entry["tabel"]
    assert "NOT ILIKE '%120K%'" in filter_km["isi"]
    assert "JANGAN gunakan '%20K%' polos" in filter_km["isi"]
    assert "srvt_wodetail" in filter_km["tabel"]
    assert "glbm_customer" not in filter_km["tabel"]


def test_kb_vanna_menyelaraskan_omzet_faktur_dan_mapping_gr_bp():
    from app.services.agen.kb_context import KB_SEMUA

    omzet = next(item for item in KB_SEMUA if item["id"] == "GL-03")
    gr_bp = next(item for item in KB_SEMUA if item["id"] == "GB-15")
    contoh_faktur = next(item for item in KB_SEMUA if item["id"] == "GS-03")

    assert "SUM(srvt_faktur.grandtotal)" in omzet["isi"]
    assert "belum terverifikasi" in gr_bp["isi"].lower()
    assert "bodypaint" in gr_bp["isi"] and "jangan menyimpulkan" in gr_bp["isi"].lower()
    assert "Jumlah faktur dan omzet faktur servis" in contoh_faktur["judul"]
    assert "Unit entry" not in contoh_faktur["judul"]


def test_generator_kb_melewati_contoh_global_opsional_yang_sudah_dihapus():
    from poc_vanna._gen_kb_context import buat_contoh

    hasil = buat_contoh({
        9631: {
            "question": "contoh",
            "sql_example": "SELECT * FROM srvt_faktur",
        },
        9632: {
            "question": "contoh berikutnya",
            "sql_example": "SELECT * FROM srvt_wo",
        },
    })

    assert [item["id"] for item in hasil] == ["CS-06", "CS-07"]
    assert hasil[0]["tabel"] == ["srvt_faktur"]
    assert hasil[1]["tabel"] == ["srvt_wo"]


@pytest.mark.parametrize("value", ["0", "0.1", "1", "2"])
def test_temperature_demo_accepts_documented_range(monkeypatch, value):
    monkeypatch.setenv("POC_TEMPERATURE", value)
    assert temperatur_demo() == float(value)


@pytest.mark.parametrize("value", ["-0.1", "2.1", "nan", "inf", "abc"])
def test_temperature_demo_rejects_invalid_values(monkeypatch, value):
    monkeypatch.setenv("POC_TEMPERATURE", value)
    with pytest.raises(ValueError, match="antara 0 dan 2"):
        temperatur_demo()
