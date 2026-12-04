"""Eval asap #617 kasus 85: dua run_sql paralel (2023, 2024); 2023 ditolak karena field metadata `metrics`, 2024
lolos, lalu jawaban deterministik menutup giliran sebelum model melihat penolakan. Perbandingan gagal di akhir.

A: jalan pintas deterministik ditahan selama ada penolakan yang belum dilihat model atau perbandingan belum lengkap.
B: field tingkat atas request_interpretation yang tidak dikenal dibuang, bukan menolak seluruh panggilan.
"""
import inspect
import json

import pytest

from app.services.agen import vanna_agen
from app.services.agen.vanna_agen import jalan_pintas_ditahan
from app.services.vanna_request_state import ContextualRunSqlArgs, buang_field_interpretasi_asing

PERTANYAAN = "Tampilkan jumlah unit terjual tahun 2023 dan tahun 2024 secara terpisah, lalu bandingkan"
SQL_2024 = ("SELECT COUNT(p.nomor) FROM untt_penjualan p WHERE NOT COALESCE(p.batal, false) "
            "AND p.tanggal >= '2024-01-01' AND p.tanggal < '2025-01-01'")
SQL_2023 = SQL_2024.replace("2024-01-01", "2023-01-01").replace("2025-01-01", "2024-01-01")


def test_penolakan_yang_belum_dilihat_model_menahan_jalan_pintas():
    assert jalan_pintas_ditahan({"_penolakan_tertunda": True}, [{"sql": SQL_2023}, {"sql": SQL_2024}],
                                "Berapa unit terjual 2024?", True)


def test_perbandingan_belum_lengkap_menahan_jalan_pintas():
    assert jalan_pintas_ditahan({}, [{"sql": SQL_2024}], PERTANYAAN, True)
    assert not jalan_pintas_ditahan({}, [{"sql": SQL_2023}, {"sql": SQL_2024}], PERTANYAAN, True)
    # Pemeriksaan jawaban dimatikan: perilaku lama.
    assert not jalan_pintas_ditahan({}, [{"sql": SQL_2024}], PERTANYAAN, False)


def test_tanpa_penolakan_dan_bukan_perbandingan_jalan_pintas_tetap_boleh():
    assert not jalan_pintas_ditahan({}, [{"sql": SQL_2024}], "Berapa unit terjual tahun 2024?", True)
    assert not jalan_pintas_ditahan({}, [], PERTANYAAN, True)


def test_penanda_dipasang_saat_tool_ditolak_dan_dilepas_saat_model_dipanggil():
    eksekusi_tool = inspect.getsource(vanna_agen._jalankan_tool_terverifikasi)
    assert eksekusi_tool.count("timing['_penolakan_tertunda']=True") == 2
    kirim = inspect.getsource(vanna_agen._kirim_permintaan_llm_terukur)
    assert kirim.count("boleh_pintas and") == 3
    assert kirim.index("timing.pop('_penolakan_tertunda'") > kirim.index("boleh_pintas and jawaban_deterministik")


ARG = {"sql": SQL_2023, "result_role": "answer",
       "request_interpretation": {"action": "refine", "domain": "penjualan", "metrics": ["unit"], "catatan": "x"}}


def test_field_metadata_asing_dibuang_dan_argumen_lolos_schema():
    with pytest.raises(Exception):
        ContextualRunSqlArgs(**ARG)
    bersih, dibuang = buang_field_interpretasi_asing(ARG)
    assert dibuang == ["metrics", "catatan"]
    assert bersih["sql"] == SQL_2023 and bersih["result_role"] == "answer"
    assert ContextualRunSqlArgs(**bersih).request_interpretation.domain == "penjualan"
    assert "metrics" in ARG["request_interpretation"]  # argumen asli tidak diubah


def test_interpretasi_berupa_teks_json_ikut_dibersihkan():
    arg = {**ARG, "request_interpretation": json.dumps(ARG["request_interpretation"])}
    bersih, dibuang = buang_field_interpretasi_asing(arg)
    assert dibuang == ["metrics", "catatan"]
    ContextualRunSqlArgs(**bersih)


@pytest.mark.parametrize("interpretasi", [
    {"result_role": "answer"}, {"sql": "SELECT 1"},
    {"domain_updates": {"penjualan": {"fact_source": "untt_penjualan", "asing": 1}}},
])
def test_field_bermakna_salah_tempat_dan_isi_bertingkat_tetap_ditolak(interpretasi):
    bersih, dibuang = buang_field_interpretasi_asing({"sql": SQL_2023, "request_interpretation": interpretasi})
    assert dibuang == []
    with pytest.raises(Exception):
        ContextualRunSqlArgs(**bersih)


@pytest.mark.parametrize("argumen", [None, {}, {"sql": "SELECT 1"}, {"request_interpretation": None},
                                     {"request_interpretation": "bukan json"}])
def test_argumen_tanpa_interpretasi_tidak_berubah(argumen):
    assert buang_field_interpretasi_asing(argumen) == (argumen, [])


def test_audit_mencatat_nama_field_metadata_yang_dibuang_secara_terbatas():
    from app.services.vanna_audit import _waktu_tahap_audit_aman
    hasil = {"durasi_tahap": {"ignored_arguments": [{"tool": "run_sql", "fields": [
        "request_interpretation.metrics", "request_interpretation.x; DROP", "rahasia", "request_interpretation." + "a" * 60,
    ]}]}}
    audit = _waktu_tahap_audit_aman(hasil)
    assert audit["ignored_arguments"] == [{"tool": "run_sql", "fields": ["request_interpretation.metrics"]}]


def test_instruksi_run_sql_meminta_coalesce_dan_count_untuk_total():
    # Eval #700-#703 kasus 88: total faktur tahun tanpa transaksi tampil sebagai sel kosong (SUM NULL) dan ringkasan
    # tidak dapat menyebut angkanya.
    from app.services.agent_results import RESULT_SELECTION_INSTRUCTION
    teks = " ".join(RESULT_SELECTION_INSTRUCTION.split())
    assert "COALESCE(SUM(x), 0) dan sertakan COUNT transaksi" in teks
