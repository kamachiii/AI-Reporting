"""Perbandingan lintas-putaran: angka putaran sebelumnya adalah bukti, bukan karangan."""
import pytest

from app.services.vanna_engine import _ringkasan_vanna_sdk_aman

try:  # pragma: no cover - mengikuti cara pytest menambahkan tests/ ke sys.path
    from contract_helpers import KontrakGuard
except ImportError:  # pragma: no cover
    from tests.contract_helpers import KontrakGuard

_SQL_2025 = ("SELECT COUNT(*) AS unit_terjual FROM penjualan "
             "WHERE tanggal >= '2025-01-01' AND tanggal < '2026-01-01'")
_SQL_2024 = ("SELECT COUNT(*) AS unit_terjual FROM penjualan "
             "WHERE tanggal >= '2024-01-01' AND tanggal < '2025-01-01'")

NARASI_BENAR = ("Penjualan mobil 2025 sebanyak 150 unit. Angka ini 22 unit lebih rendah "
                "dibandingkan tahun 2024 yang sebanyak 172 unit.")
NARASI_ARAH_SALAH = ("Penjualan mobil 2025 sebanyak 150 unit. Angka ini 22 unit lebih tinggi "
                     "dibandingkan tahun 2024 yang sebanyak 172 unit.")
NARASI_SELISIH_SALAH = ("Penjualan mobil 2025 sebanyak 150 unit. Angka ini 30 unit lebih rendah "
                        "dibandingkan tahun 2024 yang sebanyak 172 unit.")


def _previous():
    return {"tabs": [{"id": "mobil", "title": "Penjualan 2024",
                      "sql": _SQL_2024, "columns": ["unit_terjual"],
                      "rows": [[172]], "row_count": 1,
                      "scope": "Berapa unit penjualan mobil pada tahun 2024?"}]}


def _ringkasan(narrative, previous=True):
    diag = {}
    text = _ringkasan_vanna_sdk_aman(
        "Berapa unit penjualan mobil pada tahun 2025?", narrative,
        [[150]], 1, columns=["unit_terjual"], sql=_SQL_2025,
        previous_result=_previous() if previous else None, diagnostics=diag)
    return text, diag


# Kontrak tiga kasus: narasi berbukti diterima, narasi salah ditolak, dan narasi
# yang sama tanpa bukti putaran sebelumnya tetap ditolak.
_kontrak = KontrakGuard(
    lambda narasi, previous=True: _ringkasan(narasi, previous),
    konteks={"previous": True}, bukti="previous")


def test_cross_turn_comparison_is_verified_and_kept():
    text, diag = _kontrak.terima("komparasi lintas putaran yang berbukti", narasi=NARASI_BENAR)
    assert diag["matched_comparison_phrases"], diag
    assert diag["matched_comparison_phrases"][0]["coverage"] == "previous_turn_result"
    assert diag["matched_comparison_phrases"][0]["difference"] == "-22"
    assert "[perbandingan dengan hasil sebelumnya]" in diag["checked_summary"]
    assert diag["rejected_numbers"] == [] and diag["rejected_quantity_phrases"] == []
    assert "172 unit" in text


def test_cross_turn_wrong_direction_is_rejected():
    _kontrak.tolak("arah perbandingan salah", narasi=NARASI_ARAH_SALAH)


def test_cross_turn_wrong_difference_is_rejected():
    _kontrak.tolak("selisih perbandingan salah", narasi=NARASI_SELISIH_SALAH)


def test_without_previous_result_the_same_sentence_is_still_rejected():
    _kontrak.tolak_tanpa_bukti("tanpa hasil putaran sebelumnya", narasi=NARASI_BENAR)


def test_previous_value_cannot_be_quoted_without_comparison_claim():
    _kontrak.tolak("angka putaran sebelumnya tanpa klaim komparatif",
                   narasi="Total penjualan mobil pada 2025 adalah 172 unit.")


# --- Narasi gabungan (unit + omzet) seperti pada percakapan nyata 2024 -> 2025 ---
_SQL_2025_FULL = ("SELECT COUNT(*) AS unit_terjual, SUM(p.hjakhir) AS total_omzet "
                  "FROM demo_dms.untt_penjualan p "
                  "WHERE p.tanggal >= DATE '2025-01-01' AND p.tanggal < DATE '2026-01-01'")
_SQL_2024_FULL = ("SELECT COUNT(*) AS unit_penjualan, SUM(p.hjakhir) AS omzet "
                  "FROM demo_dms.untt_penjualan p "
                  "WHERE p.tanggal >= DATE '2024-01-01' AND p.tanggal < DATE '2025-01-01'")


def _previous_full():
    return {"tabs": [{"id": "mobil", "sql": _SQL_2024_FULL,
                      "columns": ["unit_penjualan", "omzet"],
                      "rows": [[172, 49_430_000_000]], "row_count": 1,
                      "scope": "Berapa unit penjualan mobil 2024 dan omzetnya?"}]}


def _ringkasan_full(narrative, previous=True):
    diag = {}
    text = _ringkasan_vanna_sdk_aman(
        "Kalau tahun 2025?", narrative, [[150, 43_275_000_000]], 1,
        columns=["unit_terjual", "total_omzet"], sql=_SQL_2025_FULL,
        previous_result=_previous_full() if previous else None, diagnostics=diag)
    return text, diag


_kontrak_full = KontrakGuard(
    lambda narasi, previous=True: _ringkasan_full(narasi, previous),
    konteks={"previous": True}, bukti="previous")

NARASI_GABUNGAN_BENAR = (
    "Pada 2025 penjualan tercatat 150 unit dengan omzet Rp 43.275.000.000. "
    "Dibandingkan 2024 (172 unit, Rp 49,43 miliar), terjadi penurunan 22 unit "
    "dan sekitar Rp 6,155 miliar omzet.")


def test_compound_comparison_uses_previous_turn_evidence():
    _, diag = _kontrak_full.terima("komparasi gabungan unit dan omzet",
                                   narasi=NARASI_GABUNGAN_BENAR)
    assert diag["rejected_numbers"] == []


def test_compound_comparison_wrong_direction_is_rejected():
    _kontrak_full.tolak("komparasi gabungan dengan arah salah", narasi=(
        "Pada 2025 penjualan tercatat 150 unit dengan omzet Rp 43.275.000.000. "
        "Dibandingkan 2024 (172 unit, Rp 49,43 miliar), terjadi kenaikan 22 unit "
        "dan sekitar Rp 6,155 miliar omzet."))


def test_compound_comparison_without_previous_result_is_rejected():
    _kontrak_full.tolak_tanpa_bukti("komparasi gabungan tanpa hasil sebelumnya",
                                    narasi=NARASI_GABUNGAN_BENAR)


def test_previous_evidence_is_read_from_stored_answer_when_sql_masked(monkeypatch):
    import asyncio, json
    from app.services import vanna_engine

    class _Pool:
        args = None
        async def fetchrow(self, sql, *args, **kwargs):
            _Pool.sql, _Pool.args = sql, args
            return {"content": json.dumps({"source": "vanna", "question": "Berapa unit 2024?",
                                           "columns": ["unit_penjualan"], "rows": [[172]],
                                           "sql": "-- disembunyikan", "row_count": 1})}

    bukti = asyncio.run(vanna_engine._bukti_putaran_sebelumnya(_Pool(), 7, 4, "TST_01"))
    assert bukti and bukti["tabs"][0]["rows"] == [[172]]
    assert "2024" in bukti["tabs"][0]["scope"]
    assert _Pool.args == (7, 4, "TST_01") and "c.user_id = $2" in _Pool.sql and "c.branch_code = $3" in _Pool.sql


def test_previous_evidence_requires_owner_and_branch():
    # Review 1.2: tanpa pemilik dan cabang tidak ada bacaan sama sekali (bukan bacaan tanpa syarat).
    import asyncio
    from app.services import vanna_engine

    class _Pool:
        async def fetchrow(self, *args, **kwargs):
            raise AssertionError("tidak boleh membaca pesan tanpa pemilik")

    assert asyncio.run(vanna_engine._bukti_putaran_sebelumnya(_Pool(), 7)) is None
    assert asyncio.run(vanna_engine._bukti_putaran_sebelumnya(_Pool(), 7, 4, None)) is None


def test_engine_passes_owned_conversation_to_previous_evidence():
    import inspect
    from app.services import vanna_engine
    src = "".join(inspect.getsource(f) for f in (  # giliran dipecah per tahap (12 Des 2026)
        vanna_engine._jalankan_mode_vanna_sdk, vanna_engine._proses_giliran_vanna, vanna_engine._jalankan_fanout_vanna, vanna_engine._panggil_agent_tunggal, vanna_engine._jawab_hasil_tunggal, vanna_engine._catat_gagal_giliran_vanna))
    assert "_bukti_putaran_sebelumnya(core_pool, owned_id, user['user_id'], branch_code)" in src


# --- Frasa arah langsung ("turun 22 unit") yang dipakai model pada percakapan
# nyata: selisih dihitung dari dua hasil yang sah, jadi harus jadi bukti walau
# jawaban hanya memuat metrik kuantitas (tanpa kolom uang).
NARASI_TURUN_LANGSUNG = ("Total penjualan unit tahun 2025 adalah 150 unit. "
                         "Ini turun 22 unit dibanding tahun 2024 (172 unit).")


def test_direct_turn_phrase_with_quantity_only_is_accepted():
    _, diag = _kontrak.terima("frasa arah langsung", narasi=NARASI_TURUN_LANGSUNG)
    assert diag["rejected_numbers"] == [], diag
    assert diag["rejected_quantity_phrases"] == [], diag


def test_direct_turn_phrase_with_wrong_delta_is_rejected():
    _kontrak.tolak("frasa arah langsung dengan selisih salah", narasi=(
        "Total penjualan unit tahun 2025 adalah 150 unit. "
        "Ini turun 30 unit dibanding tahun 2024 (172 unit)."))


def test_direct_turn_phrase_with_wrong_direction_is_rejected():
    _kontrak.tolak("frasa arah langsung dengan arah salah", narasi=(
        "Total penjualan unit tahun 2025 adalah 150 unit. "
        "Ini naik 22 unit dibanding tahun 2024 (172 unit)."))


def test_direct_turn_phrase_without_previous_result_is_rejected():
    _kontrak.tolak_tanpa_bukti("frasa arah langsung tanpa hasil sebelumnya",
                               narasi=NARASI_TURUN_LANGSUNG)


# --- Hasil sekarang berupa rincian per bulan: total seluruh baris yang lengkap
# (bucket disjoint) tetap bukti, sehingga selisih terhadap putaran sebelumnya
# boleh disebut tanpa melonggarkan verifier.
_SQL_2025_BULANAN = (
    "SELECT EXTRACT(MONTH FROM p.tanggal) AS bulan, COUNT(*) AS total_unit "
    "FROM demo_dms.untt_penjualan p "
    "WHERE EXTRACT(YEAR FROM p.tanggal) = 2025 AND p.batal = FALSE AND p.retur = FALSE "
    "GROUP BY 1 ORDER BY 1")
_ROWS_2025_BULANAN = [[1, 11], [2, 12], [3, 13], [4, 14], [5, 15], [6, 10],
                      [7, 11], [8, 12], [9, 13], [10, 14], [11, 15], [12, 10]]


def _ringkasan_bulanan(narasi, previous=True):
    diag = {}
    text = _ringkasan_vanna_sdk_aman(
        "Kalau 2025 bagaimana?", narasi, _ROWS_2025_BULANAN,
        len(_ROWS_2025_BULANAN), columns=["bulan", "total_unit"],
        sql=_SQL_2025_BULANAN,
        previous_result=_previous() if previous else None, diagnostics=diag)
    return text, diag


_kontrak_bulanan = KontrakGuard(
    lambda narasi, previous=True: _ringkasan_bulanan(narasi, previous),
    konteks={"previous": True}, bukti="previous")


def test_monthly_buckets_total_and_delta_are_evidence():
    _, diag = _kontrak_bulanan.terima(
        "total 12 bulan + selisih terhadap putaran sebelumnya",
        narasi=("Total penjualan unit tahun 2025 adalah 150 unit dari rincian 12 bulan. "
                "Ini turun 22 unit dibanding tahun 2024 (172 unit)."))
    assert diag["rejected_numbers"] == [], diag


def test_monthly_buckets_wrong_delta_is_rejected():
    _kontrak_bulanan.tolak("rincian bulanan dengan selisih salah", narasi=(
        "Total penjualan unit tahun 2025 adalah 150 unit dari rincian 12 bulan. "
        "Ini turun 30 unit dibanding tahun 2024 (172 unit)."))

# Kontrak guard: jalankan cepat dengan `pytest -m contract` sebelum mengubah
# validator/penjaga, tanpa menunggu seluruh suite.
pytestmark = pytest.mark.contract
